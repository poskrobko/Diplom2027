"""Единый формат ошибок на русском, /api/config, /api/health, реестр функций, схема БД."""

import httpx
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.ext.asyncio import create_async_engine

from app.features.flags import feature_flags
from app.features.registry import enabled_methods
from app.models import Base
from app.schemas.profiles import ProfileInput
from tests.conftest import TEST_URL
from tests.fake_ai import FakeAIService


async def test_unknown_route_and_method(client: httpx.AsyncClient) -> None:
    resp = await client.get("/api/nope")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Ресурс не найден", "code": "not_found", "fields": None}
    resp = await client.delete("/api/config")
    assert resp.status_code == 405 and resp.json()["detail"] == "Метод не поддерживается"


async def test_validation_error_format(client: httpx.AsyncClient) -> None:
    resp = await client.post("/api/auth/login", json={"password": ""})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error" and body["detail"] == "Проверьте правильность заполнения полей"
    assert body["fields"] == {"email": "Обязательное поле", "password": "Минимальная длина — 1 символ"}
    broken = await client.post("/api/auth/login", content=b"{not json", headers={"Content-Type": "application/json"})
    assert broken.status_code == 422 and broken.json()["code"] == "validation_error"


async def test_config(client: httpx.AsyncClient) -> None:
    body = (await client.get("/api/config")).json()
    assert body["edition"] == "coursework" and body["methods"] == ["topsis"]
    assert set(body["features"]) == {
        "saw",
        "vikor",
        "ahp",
        "sensitivity",
        "route",
        "ai_explanation",
        "profile_learning",
        "multi_profiles",
        "selection_compare",
        "kb_import",
        "osm_lookup",
        "kb_completeness",
        "catalog_map",
    }
    assert not any(body["features"].values())


def test_feature_overrides() -> None:
    assert feature_flags("coursework", {})["saw"] is False
    assert feature_flags("diploma", {})["route"] is True
    flags = feature_flags("coursework", {"FEATURE_SAW": "true", "FEATURE_ROUTE": "0"})
    assert flags["saw"] is True and flags["route"] is False
    assert feature_flags("diploma", {"FEATURE_ROUTE": "false"})["route"] is False
    assert [m.code for m in enabled_methods()] == ["topsis"]


async def test_health_reports_ai_state(client: httpx.AsyncClient, fake_ai: FakeAIService) -> None:
    assert (await client.get("/api/health")).json() == {"status": "ok", "db": "ok", "ai_service": "ok"}
    fake_ai.down.add("all")
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "ai_service": "unavailable"}


async def test_openapi_available(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/api/openapi.json")).json()
    assert "/api/recommendations/{run_id}/cities/{city_id}" in spec["paths"]
    assert (await client.get("/api/docs")).status_code == 200


async def test_models_match_migrations() -> None:
    """Модели SQLAlchemy и базовая миграция описывают одну и ту же схему."""
    engine = create_async_engine(TEST_URL)

    def diff(sync_conn):
        ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)

    async with engine.connect() as conn:
        changes = await conn.run_sync(diff)
    await engine.dispose()
    assert changes == []


def test_profile_json_schema() -> None:
    schema = ProfileInput.model_json_schema()
    weights = schema["$defs"]["CityWeights"]["properties"]
    assert set(weights) == {
        "trip_cost",
        "climate_comfort",
        "beach",
        "culture",
        "nature",
        "gastronomy",
        "nightlife",
        "safety",
        "family_friendly",
        "interests_match",
        "flight_time",
    }
    assert weights["beach"]["maximum"] == 5 and weights["beach"]["title"] == "Пляжный отдых"
    assert "month" in schema["$defs"]["Constraints"]["required"]
