"""Точка входа сервера «ТурПодбор»: `uvicorn app.main:app`."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai_client import AIClient
from app.api import admin, auth, catalog, kb, profiles, recommendations, reference, selections, system
from app.config import get_settings
from app.db import dispose_engine, get_session_factory
from app.errors import install_error_handlers
from app.features.registry import include_optional_routers

API_PREFIX = "/api"


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await app.state.ai_client.aclose()
        osm = getattr(app.state, "osm_client", None)  # диплом: клиент OpenStreetMap (osm_lookup)
        if osm is not None:
            await osm.aclose()
        await dispose_engine()

    app = FastAPI(
        title="ТурПодбор — API сервера",
        description="Поддержка принятия решений по подбору туристического продукта на основе предпочтений "
        "пользователя. Редакция: " + settings.edition,
        version="1.0.0",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    app.state.ai_client = AIClient.from_settings(settings, get_session_factory())

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    install_error_handlers(app)

    # Дипломные роутеры — раньше базовых: их пути (например, /selections/compare) не должны
    # перехватываться шаблонами базовых маршрутов (/selections/{selection_id}). В курсовой их нет.
    app.state.optional_features = include_optional_routers(app)
    for module in (system, auth, reference, catalog, kb, profiles, recommendations, selections, admin):
        app.include_router(module.router, prefix=API_PREFIX)
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
