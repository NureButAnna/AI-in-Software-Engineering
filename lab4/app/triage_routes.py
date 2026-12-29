"""FR-14: читання рекомендації для власної справи PaperTrail."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app import schemas
from app.models import Case, CaseTriageContext
from app.routes import _body_doc, _errors, get_db, owned_case, owned_case_body
from app.triage import Suggestion, run_triage

router = APIRouter(prefix="/api/v1", tags=["triage"])


class Context(schemas._Strict):
    description: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
        AfterValidator(schemas._require_encodable),
    ]
    priority: Literal["low", "medium", "high"] = "medium"


class TriageResponse(BaseModel):
    case_id: int
    suggestion: Suggestion
    source: Literal["mock", "rule_based"]
    fallback_used: bool
    error_code: Literal["disabled", "timeout", "unavailable", "invalid_output"] | None
    needs_review: Literal[True]
    retrieved_card_ids: list[str]
    latency_ms: float = Field(ge=0)


# Порядок перевірок успадковано з ЛР2: токен (401) → власник (404) → query й тіло (422).
@router.put(
    "/cases/{case_id}/triage-context",
    response_model=Context,
    openapi_extra=_body_doc(Context),
    responses=_errors(401, 404, 422),
)
def put_context(
    case: Case = Depends(owned_case),
    payload: Any = Depends(owned_case_body),
    db: Session = Depends(get_db),
):
    data = schemas.validate(Context, payload)
    ctx = db.get(CaseTriageContext, case.id)
    if ctx is None:
        db.add(CaseTriageContext(case_id=case.id, **data.model_dump()))
    else:
        ctx.description, ctx.priority = data.description, data.priority
    db.commit()
    return data


@router.get("/cases/{case_id}/triage-context", responses=_errors(401, 404, 422))
def get_context(case: Case = Depends(owned_case), db: Session = Depends(get_db)):
    ctx = db.get(CaseTriageContext, case.id)
    return (
        {"description": ctx.description, "priority": ctx.priority}
        if ctx
        else {"description": "", "priority": "medium"}
    )


@router.post("/cases/{case_id}/triage", response_model=TriageResponse, responses=_errors(401, 404, 422))
def triage(request: Request, case: Case = Depends(owned_case), db: Session = Depends(get_db)):
    ctx = db.get(CaseTriageContext, case.id)
    state = request.app.state
    provider = state.triage_provider_factory() if state.triage_mode == "mock" else None
    result, trace = run_triage(
        case.id,
        case.title,
        ctx.description if ctx else "",
        state.triage_mode,
        state.triage_algorithm,
        provider,
    )
    if state.triage_trace_sink is not None:
        state.triage_trace_sink(trace)
    result["case_id"] = result.pop("issue_id")
    return result
