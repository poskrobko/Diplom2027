"""Дипломная схема, конфигурация и совместимость курсовой с дипломной схемой."""

import os

import httpx
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings
from app.db import dispose_engine, get_session_factory
from app.models.diploma import diploma_metadata
from tests.conftest import TEST_URL_DIPLOMA, make_user
from tests.diploma.conftest import make_profile, make_run

DIPLOMA_TABLES = {
    "profile_ahp_comparisons",
    "profile_ahp_results",
    "profile_ahp_status",
    "profile_versions",
    "run_method_results",
    "run_method_criteria",
    "run_consensus",
    "run_agreement",
    "run_matrix",
    "run_sensitivity",
    "run_explanations",
    "selection_ratings",
    "selection_rating_criteria",
    "selection_route_items",
    "kb_import_jobs",
    "kb_import_errors",
}


async def test_config_all_features(client: httpx.AsyncClient) -> None:
    body = (await client.get("/api/config")).json()
    assert body["edition"] == "diploma"
    assert all(body["features"].values()) and len(body["features"]) == 13
    assert body["methods"] == ["topsis", "saw", "vikor"]


async def test_models_match_diploma_migrations() -> None:
    """Модели (включая дипломные таблицы и weight_mode) совпадают со схемой `upgrade heads`."""
    engine = create_async_engine(TEST_URL_DIPLOMA)

    def diff(sync_conn):
        ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
        return compare_metadata(ctx, diploma_metadata)

    async with engine.connect() as conn:
        changes = await conn.run_sync(diff)
        tables = set((await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))).scalars())
        heads = set((await conn.execute(text("SELECT version_num FROM alembic_version"))).scalars())
    await engine.dispose()
    assert changes == []
    assert tables >= DIPLOMA_TABLES and heads == {"dp0002"}  # cw0001 — зависимость (depends_on), отдельно не хранится


async def test_check_constraints(session) -> None:
    from sqlalchemy.exc import IntegrityError

    await session.execute(
        text("INSERT INTO users (email, password_hash, full_name_enc) VALUES ('c@x.by', 'h', '\\x00'::bytea)")
    )
    user_id = (await session.execute(text("SELECT id FROM users"))).scalar_one()
    await session.execute(
        text("INSERT INTO preference_profiles (user_id, name, month, nights, adults) VALUES (:u, 'p', 7, 7, 2)"),
        {"u": user_id},
    )
    pid = (await session.execute(text("SELECT id, weight_mode FROM preference_profiles"))).one()
    assert pid.weight_mode == "direct"
    await session.commit()
    for sql in (
        "UPDATE preference_profiles SET weight_mode = 'manual'",
        f"INSERT INTO profile_ahp_comparisons VALUES ({pid.id}, 'groups', 'cost', 'climate', 10)",
        "INSERT INTO profile_versions (profile_id, version_no, reason, snapshot)"
        f" VALUES ({pid.id}, 1, 'other', '{{}}')",
    ):
        try:
            await session.execute(text(sql))
            raise AssertionError(f"CHECK не сработал: {sql}")
        except IntegrityError:
            await session.rollback()
    # 1/9 при numeric(8,5) — 0.11111, допустимо.
    await session.execute(
        text(f"INSERT INTO profile_ahp_comparisons VALUES ({pid.id}, 'groups', 'cost', 'climate', 0.11111)")
    )
    await session.commit()


async def test_coursework_edition_works_on_diploma_schema(seeded, fake_ai, ai_client) -> None:
    """Курсовая редакция с лишними (дипломными) таблицами в базе работает как прежде."""
    from app.ai_client import get_ai_client
    from app.main import create_app

    os.environ["EDITION"] = "coursework"
    get_settings.cache_clear()
    try:
        app = create_app()
        app.state.ai_client = ai_client
        app.dependency_overrides[get_ai_client] = lambda: ai_client
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            assert (await c.get("/api/config")).json()["methods"] == ["topsis"]
            headers = await make_user(c, "cw@example.by")
            run = await make_run(c, headers, await make_profile(c, headers))
            assert "methods" not in run and len(run["results"]) == 3
            assert (
                await c.get(f"/api/recommendations/{run['run_id']}/methods/saw", headers=headers)
            ).status_code == 404
            second = await c.post(
                "/api/profiles", json={"name": "x"}, headers=headers
            )  # 422 — но не 409: проверка валидации раньше лимита
            assert second.status_code == 422
        async with get_session_factory()() as s:
            counts = {
                t: (await s.execute(text(f"SELECT count(*) FROM {t}"))).scalar_one()
                for t in ("run_method_results", "run_matrix", "profile_versions")
            }
        assert counts == {"run_method_results": 0, "run_matrix": 0, "profile_versions": 0}
    finally:
        os.environ["EDITION"] = "diploma"
        get_settings.cache_clear()
        await dispose_engine()
