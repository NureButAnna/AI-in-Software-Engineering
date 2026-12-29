"""HTTP-шар: токен → користувач, виклик сервісу, доменна помилка → відповідь."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import schemas, security, services
from app.errors import (
    AuthRequired,
    DomainError,
    DuplicateEmail,
    InvalidCredentials,
    NotFound,
    ValidationFailed,
)
from app.models import Case, CaseStatus, User
from app.predicates import DUE_VALUES

router = APIRouter(prefix="/api/v1")
_bearer = HTTPBearer(auto_error=False)

_HTTP_STATUS: dict[type[DomainError], int] = {
    AuthRequired: 401,
    InvalidCredentials: 401,
    NotFound: 404,
    DuplicateEmail: 409,
    ValidationFailed: 422,
}


def _error_response(status: int, code: str, message: str, details: list | None = None):
    body = {"error": {"code": code, "message": message, "details": details or []}}
    return JSONResponse(status_code=status, content=body)


def install_error_handlers(app: FastAPI) -> None:
    """Єдина форма помилок: {"error": {"code", "message", "details"}}."""

    @app.exception_handler(DomainError)
    async def _domain(_request: Request, exc: DomainError):
        status = _HTTP_STATUS.get(type(exc), 400)
        return _error_response(status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _request_validation(_request: Request, exc: RequestValidationError):
        details = [
            {
                "field": ".".join(str(p) for p in err["loc"] if p not in ("body", "path", "query")),
                "message": err["msg"],
            }
            for err in exc.errors()
        ]
        return _error_response(422, "VALIDATION_ERROR", ValidationFailed.message, details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return _error_response(404, NotFound.code, NotFound.message)
        return _error_response(exc.status_code, "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, _exc: Exception):
        # Без SQL, traceback і локальних шляхів у відповіді.
        return _error_response(500, "INTERNAL_ERROR", "Внутрішня помилка сервера")


def _body_doc(model):
    """Схема тіла для Swagger: тіло читає json_body (щоб зберегти порядок перевірок), а документує модель."""
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": model.model_json_schema()}},
        }
    }


def _errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Відповіді з помилками для Swagger у формі контракту."""
    return {code: {"model": schemas.ErrorResponse} for code in codes}


def _query(name: str, schema: dict[str, Any], *, required: bool = False) -> dict[str, Any]:
    return {"name": name, "in": "query", "required": required, "schema": schema}


_DATE_SCHEMA = {"type": "string", "format": "date"}
# Параметри перевіряє schemas.parse_*; тут — лише їх опис для Swagger.
_CASES_QUERY = {
    "parameters": [
        _query("status", {"type": "string", "enum": [s.value for s in CaseStatus]}),
        _query("due", {"type": "string", "enum": list(DUE_VALUES)}),
        _query("today", {**_DATE_SCHEMA, "description": "Обов'язковий разом із due"}),
    ]
}
_DASHBOARD_QUERY = {"parameters": [_query("today", _DATE_SCHEMA, required=True)]}


def get_db(request: Request):
    with request.app.state.session_factory() as db:
        yield db


def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise AuthRequired()
    user_id = security.verify_token(credentials.credentials, request.app.state.secret_key)
    user = services.get_user(db, user_id) if user_id is not None else None
    if user is None:
        raise AuthRequired()
    return user


def owned_case(
    request: Request,
    case_id: int = Path(gt=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Case:
    """Токен → існування й власник → відсутність query-параметрів."""
    case = services.get_owned_case(db, user.id, case_id)
    schemas.reject_query(request.query_params)
    return case


async def json_body(request: Request) -> Any:
    """Читає JSON-тіло. FastAPI розбирає Body(...) раніше за залежності, тобто раніше за 401 і 404."""
    schemas.reject_query(request.query_params)
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise ValidationFailed(
            details=[{"field": "body", "message": "Очікується Content-Type: application/json"}]
        )
    try:
        return json.loads(await request.body())
    except (ValueError, RecursionError):
        raise ValidationFailed(
            details=[{"field": "body", "message": "Некоректний JSON"}]
        ) from None


async def authorized_body(request: Request, _user: User = Depends(current_user)) -> Any:
    """Тіло запиту після перевірки токена."""
    return await json_body(request)


async def owned_case_body(request: Request, _case: Case = Depends(owned_case)) -> Any:
    """Тіло запиту після перевірки токена, існування справи та її власника."""
    return await json_body(request)


@router.post(
    "/auth/register",
    status_code=201,
    response_model=schemas.UserResponse,
    tags=["auth"],
    openapi_extra=_body_doc(schemas.RegisterRequest),
    responses=_errors(409, 422),
)
def register(payload: Any = Depends(json_body), db: Session = Depends(get_db)):
    data = schemas.validate(schemas.RegisterRequest, payload)
    user = services.register_user(db, data.email, data.password)
    return schemas.UserResponse(
        id=user.id, email=user.email, created_at=schemas.format_timestamp(user.created_at)
    )


@router.post(
    "/auth/login",
    response_model=schemas.TokenResponse,
    tags=["auth"],
    openapi_extra=_body_doc(schemas.LoginRequest),
    responses=_errors(401, 422),
)
def login(
    request: Request, payload: Any = Depends(json_body), db: Session = Depends(get_db)
):
    data = schemas.validate(schemas.LoginRequest, payload)
    user = services.authenticate(db, data.email, data.password)
    token = security.issue_token(user.id, request.app.state.secret_key)
    return schemas.TokenResponse(access_token=token)


@router.post(
    "/cases",
    status_code=201,
    response_model=schemas.CaseResponse,
    tags=["cases"],
    openapi_extra=_body_doc(schemas.CaseCreate),
    responses=_errors(401, 422),
)
def create_case(
    payload: Any = Depends(authorized_body),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    data = schemas.validate(schemas.CaseCreate, payload)
    case = services.create_case(db, user.id, data.title, data.deadline)
    return schemas.CaseResponse.from_case(case)


@router.get(
    "/cases",
    response_model=list[schemas.CaseResponse],
    tags=["cases"],
    responses=_errors(401, 422),
    openapi_extra=_CASES_QUERY,
)
def list_cases(
    request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    status, due, today = schemas.parse_cases_query(request.query_params)
    cases = services.list_cases(db, user.id, status=status, due=due, today=today)
    return [schemas.CaseResponse.from_case(c) for c in cases]


@router.get(
    "/cases/{case_id}",
    response_model=schemas.CaseDetailsResponse,
    tags=["cases"],
    responses=_errors(401, 404, 422),
)
def get_case(
    case: Case = Depends(owned_case),
    db: Session = Depends(get_db),
):
    related = services.case_details(db, case)
    return schemas.CaseDetailsResponse(
        **schemas.CaseResponse.from_case(case).model_dump(), **related
    )


@router.patch(
    "/cases/{case_id}",
    response_model=schemas.CaseResponse,
    tags=["cases"],
    openapi_extra=_body_doc(schemas.CasePatch),
    responses=_errors(401, 404, 422),
)
def patch_case(
    case: Case = Depends(owned_case),
    payload: Any = Depends(owned_case_body),
    db: Session = Depends(get_db),
):
    # Порядок перевірок: токен → існування й власник → коректність query та даних.
    data = schemas.validate(schemas.CasePatch, payload)
    case = services.update_case(db, case, data.model_dump(exclude_unset=True))
    return schemas.CaseResponse.from_case(case)


@router.patch(
    "/cases/{case_id}/status",
    response_model=schemas.CaseResponse,
    tags=["cases"],
    openapi_extra=_body_doc(schemas.StatusChange),
    responses=_errors(401, 404, 422),
)
def patch_case_status(
    case: Case = Depends(owned_case),
    payload: Any = Depends(owned_case_body),
    db: Session = Depends(get_db),
):
    data = schemas.validate(schemas.StatusChange, payload)
    case = services.change_status(db, case, data.status)
    return schemas.CaseResponse.from_case(case)


@router.delete(
    "/cases/{case_id}",
    status_code=204,
    response_class=Response,
    tags=["cases"],
    responses=_errors(401, 404, 422),
)
def delete_case(
    case: Case = Depends(owned_case),
    db: Session = Depends(get_db),
):
    services.delete_case(db, case)
    return Response(status_code=204)


@router.get(
    "/dashboard",
    response_model=schemas.DashboardResponse,
    tags=["dashboard"],
    responses=_errors(401, 422),
    openapi_extra=_DASHBOARD_QUERY,
)
def get_dashboard(
    request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    today = schemas.parse_today(request.query_params)
    data = services.dashboard(db, user.id, today)
    return schemas.DashboardResponse(
        overdue_cases=[schemas.CaseResponse.from_case(c) for c in data["overdue_cases"]],
        upcoming_cases=[schemas.CaseResponse.from_case(c) for c in data["upcoming_cases"]],
        due_reminders=data["due_reminders"],
    )
