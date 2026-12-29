"""FR-13: рекомендація документів, дат і дедлайну за листом до власної справи."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app import schemas, services
from app.models import Case, CaseLetter, User
from app.routes import (
    _DASHBOARD_QUERY,
    _body_doc,
    _errors,
    current_user,
    get_db,
    owned_case,
    owned_case_body,
)
from app.triage import Suggestion, run_triage

router = APIRouter(prefix="/api/v1", tags=["triage"])


class Letter(schemas._Strict):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
        AfterValidator(schemas._require_encodable),
    ]


class TriageResponse(BaseModel):
    case_id: int
    suggestion: Suggestion
    source: Literal["mock", "rule_based"]
    fallback_used: bool
    error_code: Literal["disabled", "timeout", "unavailable", "invalid_output"] | None
    needs_review: Literal[True]
    retrieved_card_ids: list[str]
    latency_ms: float = Field(ge=0)


def case_and_today(
    request: Request,
    case_id: int = Path(gt=0),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> tuple[Case, date]:
    """Токен (401) → власник (404) → today (422). «Сьогодні» передає клієнт, як у дашборді."""
    case = services.get_owned_case(db, user.id, case_id)
    return case, schemas.parse_today(request.query_params)


@router.put(
    "/cases/{case_id}/letter",
    response_model=Letter,
    openapi_extra=_body_doc(Letter),
    responses=_errors(401, 404, 422),
)
def put_letter(
    case: Case = Depends(owned_case),
    payload: Any = Depends(owned_case_body),
    db: Session = Depends(get_db),
):
    data = schemas.validate(Letter, payload)
    letter = db.get(CaseLetter, case.id)
    if letter is None:
        db.add(CaseLetter(case_id=case.id, text=data.text))
    else:
        letter.text = data.text
    db.commit()
    return data


@router.get("/cases/{case_id}/letter", responses=_errors(401, 404, 422))
def get_letter(case: Case = Depends(owned_case), db: Session = Depends(get_db)) -> dict[str, str]:
    letter = db.get(CaseLetter, case.id)
    return {"text": letter.text if letter else ""}


@router.post(
    "/cases/{case_id}/triage",
    response_model=TriageResponse,
    openapi_extra=_DASHBOARD_QUERY,
    responses=_errors(401, 404, 422),
)
def triage(
    request: Request,
    target: tuple[Case, date] = Depends(case_and_today),
    db: Session = Depends(get_db),
):
    """Лише рекомендує. Дедлайн справи людина змінює сама через PATCH /cases/{case_id}."""
    case, today = target
    letter = db.get(CaseLetter, case.id)
    state = request.app.state
    provider = state.triage_provider_factory() if state.triage_mode == "mock" else None
    result, trace = run_triage(
        case.id,
        case.title,
        letter.text if letter else "",
        today,
        state.triage_mode,
        state.triage_algorithm,
        provider,
    )
    if state.triage_trace_sink is not None:
        state.triage_trace_sink(trace)
    return result
