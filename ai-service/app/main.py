"""Точка входа ИИ-сервиса «ТурПодбор» (движок подбора).

Запуск: .venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.config import Settings, get_settings
from app.container import Container, build_container
from app.embeddings import EmbeddingProvider
from app.errors import install_error_handlers
from app.features import enabled_feature_routers
from app.llm import LLMProvider
from app.routers import embed, health, match, profile, rank
from app.security import require_service_token

log = logging.getLogger("ai_service")


def create_app(
    settings: Settings | None = None,
    llm: LLMProvider | None = None,
    embedder: EmbeddingProvider | None = None,
    features: dict[str, bool] | None = None,
    container: Container | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    c = container or build_container(settings, llm=llm, embedder=embedder, features=features)
    if not settings.ai_service_token.get_secret_value():
        log.warning("AI_SERVICE_TOKEN не задан — все защищённые запросы будут отклонены")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await c.aclose()

    app = FastAPI(
        title="ТурПодбор — интеллектуальный сервис",
        version="1.0.0",
        description="Методы МПР, семантическое сопоставление интересов, разбор текста LLM, маршруты",
        lifespan=lifespan,
    )
    st = app.state
    st.settings = c.settings
    st.features = c.features
    st.reference = c.reference
    st.llm = c.llm
    st.embedder = c.embedder
    st.llm_breaker = c.llm_breaker
    st.embed_breaker = c.embed_breaker
    st.parse_service = c.parse_service
    st.embedding_service = c.embedding_service
    st.matching_service = c.matching_service
    st.explain_service = c.explain_service

    install_error_handlers(app)
    app.include_router(health.router, prefix="/v1")
    protected = [Depends(require_service_token)]
    for module in (rank, embed, match, profile):
        app.include_router(module.router, prefix="/v1", dependencies=protected)
    # Дипломные эндпоинты — только при включённых флагах редакции (иначе 404).
    for module_name in enabled_feature_routers(c.features):
        app.include_router(importlib.import_module(module_name).router, prefix="/v1", dependencies=protected)
    return app


def _lazy_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()


app = _lazy_app()
