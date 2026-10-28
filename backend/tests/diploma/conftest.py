"""Фикстуры тестов дипломной редакции (EDITION=diploma, база TEST_DATABASE_URL_DIPLOMA)."""

import httpx
import pytest
from sqlalchemy import text

from app.db import get_session_factory
from tests.conftest import profile_payload

# Координаты объектов Антальи (в общем наборе демо-данных тестов их нет).
ANTALYA_GEO = {
    "Пляж Лара": (36.8580, 30.7860, None),
    "Аквапарк Аквалэнд": (36.8640, 30.6370, "Mo-Su 10:00-18:00"),
    "Ворота Адриана": (None, None, None),  # без координат — «no_coordinates»
}
HOTELS_GEO = {
    "Лара Бич Резорт": (36.8600, 30.7900),
    "Калеичи Бутик": (36.8840, 30.7060),
    "Коньяалты Сити": (36.8800, 30.6600),
}


@pytest.fixture
async def geo(seeded) -> None:
    async with get_session_factory()() as s:
        for name, (lat, lon, hours) in ANTALYA_GEO.items():
            await s.execute(
                text("UPDATE attractions SET latitude = :lat, longitude = :lon, opening_hours = :h WHERE name = :n"),
                {"lat": lat, "lon": lon, "h": hours, "n": name},
            )
        for name, (lat, lon) in HOTELS_GEO.items():
            await s.execute(
                text("UPDATE hotels SET latitude = :lat, longitude = :lon WHERE name = :n"),
                {"lat": lat, "lon": lon, "n": name},
            )
        await s.commit()


async def make_profile(client: httpx.AsyncClient, headers: dict, **overrides) -> int:
    resp = await client.post("/api/profiles", json=profile_payload(**overrides), headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def make_run(client: httpx.AsyncClient, headers: dict, profile_id: int) -> dict:
    resp = await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def city_id(name: str) -> int:
    async with get_session_factory()() as s:
        return (await s.execute(text("SELECT id FROM cities WHERE name = :n"), {"n": name})).scalar_one()


async def table_counts() -> dict[str, int]:
    """Число строк во всех таблицах схемы (для проверки «ничего не записано»)."""
    async with get_session_factory()() as s:
        names = (
            (await s.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")))
            .scalars()
            .all()
        )
        return {n: (await s.execute(text(f'SELECT count(*) FROM "{n}"'))).scalar_one() for n in names}
