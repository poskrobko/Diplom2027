"""Общие фикстуры: тестовые БД, схема из миграций, фейковый ИИ-сервис, клиенты API.

Тесты обеих редакций запускаются одной командой `pytest`: тесты из каталога tests/diploma/
выполняются с EDITION=diploma на отдельной базе TEST_DATABASE_URL_DIPLOMA (схема `alembic upgrade heads`),
остальные — с EDITION=coursework на TEST_DATABASE_URL (схема `coursework@head`). Переключение
редакции между тестами — фикстура `edition` (сброс настроек и пула соединений).
"""

import os
import threading
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
_env = dotenv_values(ROOT / ".env")
TEST_URL = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL")
if not TEST_URL:
    raise RuntimeError("Не задан TEST_DATABASE_URL (корневой .env)")
TEST_URL_DIPLOMA = os.environ.get("TEST_DATABASE_URL_DIPLOMA") or _env.get("TEST_DATABASE_URL_DIPLOMA")
# Сервер в тестах работает только с тестовой БД.
os.environ["DATABASE_URL"] = TEST_URL
os.environ["AI_SERVICE_TOKEN"] = "test-service-token"
os.environ["AI_SERVICE_URL"] = "http://ai.test"
os.environ["EDITION"] = "coursework"

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.ai_client import AIClient, get_ai_client  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import dispose_engine, get_session_factory  # noqa: E402
from app.security.rate_limit import login_limiter  # noqa: E402
from app.services.reference_sync import sync_reference  # noqa: E402
from tests.fake_ai import TOKEN, FakeAIService  # noqa: E402

get_settings.cache_clear()
FIXTURE_SEED = Path(__file__).parent / "fixtures" / "seed"


def _in_thread(fn) -> None:
    """alembic env.py вызывает asyncio.run — запускаем в отдельном потоке, вне цикла тестов."""
    errors: list[BaseException] = []

    def target() -> None:
        try:
            fn()
        except BaseException as exc:
            errors.append(exc)

    t = threading.Thread(target=target)
    t.start()
    t.join()
    if errors:
        raise errors[0]


def _reset_and_migrate(url: str = TEST_URL, target: str = "coursework@head") -> None:
    import asyncio

    from alembic import command
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.cli import alembic_config

    async def drop_all() -> None:
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            names = (
                (await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")))
                .scalars()
                .all()
            )
            for name in names:
                await conn.execute(text(f'DROP TABLE IF EXISTS "{name}" CASCADE'))
        await engine.dispose()

    asyncio.run(drop_all())
    cfg = alembic_config()
    cfg.attributes["database_url"] = url
    cfg.attributes["configure_logging"] = False
    command.upgrade(cfg, target)


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    _in_thread(_reset_and_migrate)


_active = {"edition": "coursework", "diploma_ready": False}


def _edition_of(request: pytest.FixtureRequest) -> str:
    return "diploma" if "diploma" in Path(str(request.node.path)).parts else "coursework"


@pytest.fixture(autouse=True)
async def edition(request: pytest.FixtureRequest, database) -> str:
    """Редакция теста по каталогу; при смене — другая БД, EDITION и пул соединений."""
    wanted = _edition_of(request)
    if wanted == "diploma" and not _active["diploma_ready"]:
        if not TEST_URL_DIPLOMA:
            pytest.skip("Не задан TEST_DATABASE_URL_DIPLOMA — тесты дипломной редакции пропущены")
        _in_thread(lambda: _reset_and_migrate(TEST_URL_DIPLOMA, "heads"))
        _active["diploma_ready"] = True
    if wanted != _active["edition"]:
        os.environ["DATABASE_URL"] = TEST_URL_DIPLOMA if wanted == "diploma" else TEST_URL  # type: ignore[assignment]
        os.environ["EDITION"] = wanted
        get_settings.cache_clear()
        await dispose_engine()
        _active["edition"] = wanted
    return wanted


@pytest.fixture(autouse=True)
async def clean_db(edition) -> AsyncIterator[None]:
    async with get_session_factory()() as session:
        names = (
            (
                await session.execute(
                    text(
                        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                    )
                )
            )
            .scalars()
            .all()
        )
        await session.execute(text("TRUNCATE " + ", ".join(f'"{n}"' for n in names) + " RESTART IDENTITY CASCADE"))
        await session.commit()
        await sync_reference(session)
    login_limiter.clear()
    yield


@pytest.fixture(scope="session", autouse=True)
async def _dispose() -> AsyncIterator[None]:
    yield
    await dispose_engine()


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as s:
        yield s


@pytest.fixture
def fake_ai() -> FakeAIService:
    return FakeAIService()


@pytest.fixture
def ai_client(fake_ai: FakeAIService) -> AIClient:
    return AIClient("http://ai.test", TOKEN, get_session_factory(), transport=fake_ai.transport())


@pytest.fixture
async def client(ai_client: AIClient) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import create_app

    app = create_app()
    app.state.ai_client = ai_client
    app.dependency_overrides[get_ai_client] = lambda: ai_client
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def seeded(session: AsyncSession) -> None:
    from app.services.seed import load_seed

    await load_seed(session, FIXTURE_SEED)


async def make_user(
    client: httpx.AsyncClient, email: str, role: str = "tourist", password: str = "Secret123"
) -> dict[str, str]:
    """Регистрирует пользователя, при необходимости повышает роль; возвращает заголовок авторизации."""
    resp = await client.post(
        "/api/auth/register", json={"email": email, "password": password, "full_name": "Тестовый Пользователь"}
    )
    assert resp.status_code == 201, resp.text
    if role != "tourist":
        async with get_session_factory()() as s:
            await s.execute(text("UPDATE users SET role = :r WHERE email = :e"), {"r": role, "e": email})
            await s.commit()
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
async def tourist(client: httpx.AsyncClient) -> dict[str, str]:
    return await make_user(client, "tourist@example.by")


@pytest.fixture
async def expert(client: httpx.AsyncClient) -> dict[str, str]:
    return await make_user(client, "expert@example.by", "expert")


@pytest.fixture
async def admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await make_user(client, "admin@example.by", "admin")


def profile_payload(**overrides) -> dict:
    payload = {
        "name": "Отпуск летом",
        "source": "form",
        "constraints": {
            "month": 7,
            "nights": 7,
            "adults": 2,
            "children": 1,
            "budget_usd": 4000,
            "visa_free_only": True,
            "max_flight_hours": 5,
            "preferred_climate": "warm",
            "excluded_country_ids": [],
        },
        "weights": {
            "trip_cost": 5,
            "climate_comfort": 4,
            "beach": 5,
            "culture": 2,
            "nature": 3,
            "gastronomy": 3,
            "nightlife": 0,
            "safety": 4,
            "family_friendly": 5,
            "interests_match": 3,
            "flight_time": 3,
        },
        "interests_text": "тёплое море, пляж, аквапарк для детей",
        "interest_categories": ["beach", "family", "history"],
        "hotel": {
            "weights": {"price_per_night": 4, "stars": 3, "rating": 4, "distance_center": 2, "amenities_match": 4},
            "min_stars": 3,
            "amenities": ["pool", "breakfast", "family_rooms"],
        },
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(payload.get(key), dict):
            payload[key] = {**payload[key], **value}
        else:
            payload[key] = value
    return payload
