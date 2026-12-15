"""Фабрика застосунку. Запуск: python -m uvicorn app.main:create_app --factory --host 127.0.0.1"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.database import create_db_engine, init_db, resolve_db_path
from app.routes import install_error_handlers, router
from app.triage_routes import router as triage_router
from app.providers import MockLLM


def create_app(db_path: str | Path | None = None, secret_key: str | None = None, *, provider_mode=None, algorithm=None, provider_factory=None, trace_sink=None) -> FastAPI:
    """Створює застосунок із явно вказаною базою.

    Тести завжди передають шлях до тимчасової бази; без аргументу використовується
    PAPERTRAIL_DB або data/app.db.
    """
    engine = create_db_engine(resolve_db_path(db_path))
    init_db(engine)

    app = FastAPI(title="PaperTrail API", version="0.2")
    app.state.engine = engine
    app.state.session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    # Без PAPERTRAIL_SECRET_KEY токени чинні лише до перезапуску процесу.
    app.state.secret_key = (
        secret_key or os.environ.get("PAPERTRAIL_SECRET_KEY") or secrets.token_hex(32)
    )

    app.state.triage_mode = provider_mode or os.getenv("PAPERTRAIL_TRIAGE_PROVIDER", "disabled")
    app.state.triage_algorithm = algorithm or os.getenv("PAPERTRAIL_TRIAGE_ALGORITHM", "basic")
    if app.state.triage_mode not in ("disabled", "mock") or app.state.triage_algorithm not in ("basic", "agent"):
        raise ValueError("Invalid triage configuration")
    # Для демонстрації mock без мережі: явно задана відповідь або помилка.
    def demo_mock():
        scenario = os.getenv("PAPERTRAIL_MOCK_SCENARIO", "valid")
        if scenario == "timeout":
            return MockLLM(TimeoutError())
        if scenario == "invalid":
            return MockLLM("{")
        import json
        suggestion = {"category": "frontend", "priority": "low", "summary": "Колір рамки відрізняється від макета."}
        if app.state.triage_algorithm == "agent":
            if scenario == "lookup":
                return MockLLM(json.dumps({"action": "lookup_card", "card_id": "C-ACCOUNT"}), json.dumps({"action": "finish", "suggestion": {"category": "account", "priority": "high", "summary": "Порушення доступу до приватних заявок."}}, ensure_ascii=False))
            return MockLLM(json.dumps({"action": "finish", "suggestion": suggestion}, ensure_ascii=False))
        return MockLLM(json.dumps(suggestion, ensure_ascii=False))
    app.state.triage_provider_factory = provider_factory or demo_mock
    app.state.triage_trace_sink = trace_sink
    install_error_handlers(app)
    app.include_router(router)
    app.include_router(triage_router)

    @app.get("/health", tags=["technical"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
