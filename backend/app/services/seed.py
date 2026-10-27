"""Загрузка демонстрационных данных формата docs/contracts/07-seed-format.md.

Идемпотентно: записи ищутся по естественным ключам (ISO-код страны, страна + название города,
город + название отеля/достопримечательности, город + месяц, город + критерий). Существующие записи
не перезаписываются — после развёртывания справочник ведёт эксперт.
"""

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Amenity,
    Attraction,
    AttractionCategory,
    City,
    CityClimate,
    CityScore,
    Country,
    Criterion,
    Hotel,
)
from app.schemas.catalog import VisaRegime
from app.services.reference_sync import sync_reference

SEED_FILES = ("countries.json", "cities.json", "climate.json", "hotels.json", "attractions.json")
EXPERT_SCORE_KEYS = ("beach", "culture", "nature", "gastronomy", "nightlife", "safety", "family_friendly")


class SeedError(Exception):
    pass


class _Row(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CountryRow(_Row):
    iso_code: str = Field(min_length=2, max_length=2)
    name: str = Field(min_length=1)
    visa_regime: VisaRegime
    currency_code: str = Field(min_length=3, max_length=3)
    description: str = ""


class CityRow(_Row):
    key: str = Field(min_length=1)
    country_iso: str = Field(min_length=2, max_length=2)
    name: str = Field(min_length=1)
    latitude: float
    longitude: float
    description: str = ""
    avg_daily_cost_usd: float = Field(gt=0)
    flight_price_usd: float = Field(ge=0)
    flight_hours: float = Field(gt=0)
    scores: dict[str, float] = Field(default_factory=dict)


class ClimateRow(_Row):
    city_key: str
    month: int = Field(ge=1, le=12)
    avg_temp_c: float
    precipitation_mm: float = Field(ge=0)
    sea_temp_c: float | None = None


class HotelRow(_Row):
    city_key: str
    name: str = Field(min_length=1)
    stars: int = Field(ge=1, le=5)
    rating: float = Field(ge=0, le=10)
    price_per_night_usd: float = Field(gt=0)
    distance_center_km: float = Field(ge=0)
    latitude: float | None = None
    longitude: float | None = None
    description: str = ""
    amenities: list[str] = Field(default_factory=list)


class AttractionRow(_Row):
    city_key: str
    name: str = Field(min_length=1)
    category: str
    description: str = Field(min_length=1)
    latitude: float | None = None
    longitude: float | None = None
    visit_duration_min: int = Field(gt=0)
    price_usd: float = Field(0, ge=0)
    popularity: int = Field(5, ge=1, le=10)
    opening_hours: str | None = None


@dataclass
class SeedReport:
    created: dict[str, int] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=dict)

    def add(self, kind: str, created: bool) -> None:
        bucket = self.created if created else self.skipped
        bucket[kind] = bucket.get(kind, 0) + 1


def _read(path: Path, name: str, model: type[_Row]) -> list[Any]:
    file = path / name
    if not file.exists():
        return []
    try:
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SeedError(f"{name}: некорректный JSON (строка {exc.lineno})") from exc
    if not isinstance(raw, list):
        raise SeedError(f"{name}: ожидается массив объектов")
    rows = []
    for index, item in enumerate(raw):
        try:
            rows.append(model.model_validate(item))
        except ValidationError as exc:
            first = exc.errors()[0]
            loc = ".".join(str(p) for p in first["loc"])
            raise SeedError(f"{name}[{index}]: поле «{loc}» — {first['msg']}") from exc
    return rows


def missing_files(path: Path) -> list[str]:
    return [name for name in SEED_FILES if not (path / name).exists()]


def read_seed_dir(path: Path) -> tuple[list[Any], ...]:
    """Читает и проверяет все файлы каталога (синхронно, вызывается в отдельном потоке)."""
    if not path.is_dir():
        raise SeedError(f"Каталог с демо-данными не найден: {path}")
    if len(missing_files(path)) == len(SEED_FILES):
        raise SeedError(f"В каталоге {path} нет файлов демо-данных ({', '.join(SEED_FILES)})")
    return (
        _read(path, "countries.json", CountryRow),
        _read(path, "cities.json", CityRow),
        _read(path, "climate.json", ClimateRow),
        _read(path, "hotels.json", HotelRow),
        _read(path, "attractions.json", AttractionRow),
    )


async def load_seed(session: AsyncSession, path: Path) -> SeedReport:
    """Загружает каталог seed/ в одной транзакции; при ошибке данных — SeedError, ничего не сохраняется."""
    rows = await asyncio.to_thread(read_seed_dir, path)
    await sync_reference(session)
    report = SeedReport()
    try:
        await _load(session, report, *rows)
    except SeedError:
        await session.rollback()
        raise
    await session.commit()
    return report


async def _load(session, report, countries_rows, cities_rows, climate_rows, hotel_rows, attraction_rows) -> None:
    countries = {c.iso_code: c for c in (await session.scalars(select(Country))).all()}
    for row in countries_rows:
        iso = row.iso_code.upper()
        if iso in countries:
            report.add("countries", False)
            continue
        country = Country(
            iso_code=iso,
            name=row.name,
            visa_regime=row.visa_regime,
            currency_code=row.currency_code.upper(),
            description=row.description,
        )
        session.add(country)
        countries[iso] = country
        report.add("countries", True)
    await session.flush()

    criteria = {c.code: c for c in (await session.scalars(select(Criterion))).all()}
    existing_cities = {
        (c.country_id, c.name): c
        for c in (
            await session.scalars(select(City).options(selectinload(City.climate), selectinload(City.scores)))
        ).all()
    }
    cities: dict[str, City] = {}
    for row in cities_rows:
        country = countries.get(row.country_iso.upper())
        if country is None:
            raise SeedError(f"cities.json: город «{row.name}» ссылается на неизвестную страну {row.country_iso}")
        if row.key in cities:
            raise SeedError(f"cities.json: ключ «{row.key}» повторяется")
        city = existing_cities.get((country.id, row.name))
        if city is None:
            city = City(
                country_id=country.id,
                name=row.name,
                latitude=row.latitude,
                longitude=row.longitude,
                description=row.description,
                avg_daily_cost_usd=row.avg_daily_cost_usd,
                flight_price_usd=row.flight_price_usd,
                flight_hours=row.flight_hours,
            )
            city.climate, city.scores = [], []
            session.add(city)
            report.add("cities", True)
        else:
            report.add("cities", False)
        cities[row.key] = city
        unknown = set(row.scores) - set(EXPERT_SCORE_KEYS)
        if unknown:
            raise SeedError(f"cities.json: у города «{row.name}» неизвестные оценки: {', '.join(sorted(unknown))}")
        have = {s.criterion_id for s in city.scores}
        for code, value in row.scores.items():
            if not 0 <= value <= 10:
                raise SeedError(f"cities.json: оценка {code} города «{row.name}» вне диапазона 0–10")
            if criteria[code].id not in have:
                city.scores.append(CityScore(criterion_id=criteria[code].id, value=value))
                report.add("scores", True)
    await session.flush()

    for row in climate_rows:
        city = _city(cities, row.city_key, "climate.json")
        if any(c.month == row.month for c in city.climate):
            report.add("climate", False)
            continue
        city.climate.append(
            CityClimate(
                month=row.month,
                avg_temp_c=row.avg_temp_c,
                precipitation_mm=row.precipitation_mm,
                sea_temp_c=row.sea_temp_c,
            )
        )
        report.add("climate", True)
    await session.flush()

    amenities = {a.code: a for a in (await session.scalars(select(Amenity))).all()}
    hotels = {(h.city_id, h.name) for h in (await session.scalars(select(Hotel))).all()}
    for row in hotel_rows:
        city = _city(cities, row.city_key, "hotels.json")
        if (city.id, row.name) in hotels:
            report.add("hotels", False)
            continue
        unknown = [code for code in row.amenities if code not in amenities]
        if unknown:
            raise SeedError(f"hotels.json: у отеля «{row.name}» неизвестные удобства: {', '.join(unknown)}")
        hotel = Hotel(
            city_id=city.id,
            name=row.name,
            stars=row.stars,
            rating=row.rating,
            price_per_night_usd=row.price_per_night_usd,
            distance_center_km=row.distance_center_km,
            latitude=row.latitude,
            longitude=row.longitude,
            description=row.description,
            is_demo=True,
        )
        hotel.amenities = [amenities[code] for code in dict.fromkeys(row.amenities)]
        session.add(hotel)
        hotels.add((city.id, row.name))
        report.add("hotels", True)
    await session.flush()

    categories = {c.code: c for c in (await session.scalars(select(AttractionCategory))).all()}
    attractions = {(a.city_id, a.name) for a in (await session.scalars(select(Attraction))).all()}
    for row in attraction_rows:
        city = _city(cities, row.city_key, "attractions.json")
        if (city.id, row.name) in attractions:
            report.add("attractions", False)
            continue
        category = categories.get(row.category)
        if category is None:
            raise SeedError(f"attractions.json: у «{row.name}» неизвестная категория {row.category}")
        session.add(
            Attraction(
                city_id=city.id,
                category_id=category.id,
                name=row.name,
                description=row.description,
                latitude=row.latitude,
                longitude=row.longitude,
                visit_duration_min=row.visit_duration_min,
                price_usd=row.price_usd,
                popularity=row.popularity,
                opening_hours=row.opening_hours,
            )
        )
        attractions.add((city.id, row.name))
        report.add("attractions", True)
    await session.flush()


def _city(cities: dict[str, City], key: str, file: str) -> City:
    city = cities.get(key)
    if city is None:
        raise SeedError(f"{file}: неизвестный city_key «{key}»")
    return city
