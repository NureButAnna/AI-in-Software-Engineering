"""FR-14: читання рекомендації для власної справи PaperTrail."""
from typing import Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app import services
from app.models import CaseTriageContext, User
from app.routes import current_user, get_db
from app.triage import Suggestion, run_triage

router = APIRouter(prefix="/api/v1", tags=["triage"])


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    description: str = Field(min_length=1, max_length=4000)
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


@router.put("/cases/{case_id}/triage-context", response_model=Context)
def put_context(payload: Context, case_id: int = Path(gt=0), user: User = Depends(current_user), db: Session = Depends(get_db)):
    services.get_owned_case(db, user.id, case_id)
    ctx = db.get(CaseTriageContext, case_id)
    if ctx is None:
        ctx = CaseTriageContext(case_id=case_id, **payload.model_dump())
        db.add(ctx)
    else:
        ctx.description, ctx.priority = payload.description, payload.priority
    db.commit()
    return payload


@router.get("/cases/{case_id}/triage-context")
def get_context(case_id: int = Path(gt=0), user: User = Depends(current_user), db: Session = Depends(get_db)):
    services.get_owned_case(db, user.id, case_id)
    ctx = db.get(CaseTriageContext, case_id)
    return {"description": ctx.description, "priority": ctx.priority} if ctx else {"description": "", "priority": "medium"}


@router.post("/cases/{case_id}/triage", response_model=TriageResponse)
def triage(request: Request, case_id: int = Path(gt=0), user: User = Depends(current_user), db: Session = Depends(get_db)):
    case = services.get_owned_case(db, user.id, case_id)
    ctx = db.get(CaseTriageContext, case_id)
    state = request.app.state
    provider = state.triage_provider_factory() if state.triage_mode == "mock" else None
    result, trace = run_triage(case.id, case.title, ctx.description if ctx else "", state.triage_mode, state.triage_algorithm, provider)
    if state.triage_trace_sink is not None:
        state.triage_trace_sink(trace)
    result["case_id"] = result.pop("issue_id")
    return result
