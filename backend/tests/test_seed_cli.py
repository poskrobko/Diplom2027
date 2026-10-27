"""Загрузка демо-данных (идемпотентность), демо-аккаунты, синхронизация справочников, CLI."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import build_parser, migration_target
from app.models import Attraction, City, CityClimate, CityScore, Country, Criterion, Hotel, User
from app.services.auth import create_demo_users
from app.services.reference_sync import sync_reference
from app.services.seed import SeedError, load_seed
from tests.conftest import FIXTURE_SEED


async def _count(session: AsyncSession, model) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def test_seed_fixture_idempotent(session: AsyncSession) -> None:
    report = await load_seed(session, FIXTURE_SEED)
    assert report.created == {"countries": 4, "cities": 5, "scores": 35, "climate": 60, "hotels": 11, "attractions": 15}
    counts = [await _count(session, m) for m in (Country, City, CityClimate, CityScore, Hotel, Attraction)]
    assert counts == [4, 5, 60, 35, 11, 15]

    again = await load_seed(session, FIXTURE_SEED)
    assert again.created == {}
    assert again.skipped == {"countries": 4, "cities": 5, "climate": 60, "hotels": 11, "attractions": 15}
    assert [await _count(session, m) for m in (Country, City, CityClimate, CityScore, Hotel, Attraction)] == counts
    hotel = await session.scalar(select(Hotel).where(Hotel.name == "Лара Бич Резорт"))
    assert hotel.is_demo is True


async def test_seed_errors_roll_back(session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(SeedError, match="не найден"):
        await load_seed(session, tmp_path / "absent")
    with pytest.raises(SeedError, match="нет файлов"):
        await load_seed(session, tmp_path)
    for name in ("countries.json", "cities.json"):
        (tmp_path / name).write_text((FIXTURE_SEED / name).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "hotels.json").write_text(
        json.dumps(
            [
                {
                    "city_key": "atlantis",
                    "name": "X",
                    "stars": 3,
                    "rating": 8,
                    "price_per_night_usd": 50,
                    "distance_center_km": 1,
                    "amenities": [],
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(SeedError, match="неизвестный city_key «atlantis»"):
        await load_seed(session, tmp_path)
    assert await _count(session, Country) == 0  # транзакция откатилась

    (tmp_path / "hotels.json").write_text(
        json.dumps([{"city_key": "antalya", "name": "X", "stars": 9}]), encoding="utf-8"
    )
    with pytest.raises(SeedError, match=r"hotels\.json\[0\]"):
        await load_seed(session, tmp_path)


async def test_reference_sync_keeps_admin_edits(session: AsyncSession) -> None:
    criterion = await session.scalar(select(Criterion).where(Criterion.code == "beach"))
    criterion.name = "Пляжи (изменено)"
    criterion.is_active = False
    await session.commit()
    report = await sync_reference(session)
    assert (report.criteria_added, report.categories_added, report.amenities_added) == (0, 0, 0)
    await session.refresh(criterion)
    assert criterion.name == "Пляжи (изменено)" and criterion.is_active is False
    assert await _count(session, Criterion) == 16


async def test_demo_users_idempotent(session: AsyncSession) -> None:
    created = await create_demo_users(session)
    assert [(e, r) for e, r, _ in created] == [
        ("admin@tourpodbor.by", "admin"),
        ("expert@tourpodbor.by", "expert"),
        ("tourist@tourpodbor.by", "tourist"),
    ]
    assert all(len(p) == 16 and any(c.isdigit() for c in p) for _, _, p in created)
    assert await create_demo_users(session) == []
    assert await _count(session, User) == 3


def test_cli_commands_parse() -> None:
    parser = build_parser()
    assert parser.parse_args(["seed", "--path", "..\\seed"]).path == "..\\seed"
    assert parser.parse_args(["create-demo-users", "--output", "..\\runtime\\demo-accounts.txt"]).output
    assert parser.parse_args(["restore", "--file", "tourpodbor_20261027_120000.dump.enc"]).yes is False
    args = parser.parse_args(["embeddings-rebuild", "--only-stale"])
    assert args.all is False
    for name in ("migrate", "backup", "export-schema"):
        assert parser.parse_args([name]).command == name
    assert migration_target("coursework") == "coursework@head" and migration_target("diploma") == "heads"
