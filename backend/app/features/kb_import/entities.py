"""Проверка и применение строк импорта по сущностям (города, климат, отели, достопримечательности).

Записи ищутся по естественным ключам, как в seed: страна + название города, город + месяц,
город + название отеля / достопримечательности. Найдена — обновляется, нет — создаётся.
Город в строках климата, отелей и достопримечательностей задаётся `city_id`, парой
`country_iso` + `city` или ключом `city_key` из seed/cities.json (формат демо-данных).
"""

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import ROOT_DIR
from app.errors import translate_error
from app.models import Amenity, Attraction, AttractionCategory, City, CityClimate, CityScore, Country, Criterion, Hotel

EXPERT_SCORES = ("beach", "culture", "nature", "gastronomy", "nightlife", "safety", "family_friendly")

# Понятные сообщения для полей с диапазонами (иначе — общий перевод ошибки Pydantic).
FIELD_MESSAGES = {
    "stars": "Звёздность должна быть от 1 до 5",
    "rating": "Рейтинг гостей должен быть от 0 до 10",
    "popularity": "Популярность должна быть от 1 до 10",
    "month": "Месяц должен быть от 1 до 12",
    "latitude": "Широта должна быть от −90 до 90",
    "longitude": "Долгота должна быть от −180 до 180",
    "price_per_night_usd": "Цена за ночь должна быть больше 0",
    "distance_center_km": "Расстояние до центра не может быть отрицательным",
    "avg_daily_cost_usd": "Ежедневные расходы должны быть больше 0",
    "flight_price_usd": "Стоимость перелёта не может быть отрицательной",
    "flight_hours": "Время перелёта должно быть больше 0",
    "precipitation_mm": "Осадки не могут быть отрицательными",
    "visit_duration_min": "Длительность посещения — от 1 до 1440 минут",
    "price_usd": "Цена не может быть отрицательной",
    "country_iso": "Код страны — две латинские буквы",
}
RANGE_ERRORS = {"greater_than", "greater_than_equal", "less_than", "less_than_equal", "string_pattern_mismatch"}


class _Row(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class CityRefRow(_Row):
    city_id: int | None = None
    country_iso: str | None = Field(None, pattern=r"^[A-Za-z]{2}$")
    city: str | None = Field(None, max_length=100)
    city_key: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _aliases(cls, data: Any) -> Any:
        if isinstance(data, dict) and "city" not in data and "city_name" in data:
            data = {**data, "city": data["city_name"]}
        return data


class CityRow(_Row):
    key: str | None = None
    country_iso: str = Field(pattern=r"^[A-Za-z]{2}$")
    name: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    description: str = Field("", max_length=5000)
    avg_daily_cost_usd: float = Field(gt=0, le=100000)
    flight_price_usd: float = Field(ge=0, le=100000)
    flight_hours: float = Field(gt=0, le=99)
    scores: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _flat_scores(cls, data: Any) -> Any:
        """CSV: оценки в столбцах score_<код>."""
        if isinstance(data, dict):
            flat = {k.removeprefix("score_"): v for k, v in data.items() if k.startswith("score_")}
            if flat:
                data = {**data, "scores": {**(data.get("scores") or {}), **flat}}
        return data

    @field_validator("scores")
    @classmethod
    def _scores(cls, value: dict[str, float]) -> dict[str, float]:
        unknown = sorted(set(value) - set(EXPERT_SCORES))
        if unknown:
            raise ValueError("Неизвестные оценки: " + ", ".join(unknown))
        bad = sorted(k for k, v in value.items() if not 0 <= v <= 10)
        if bad:
            raise ValueError("Оценки должны быть от 0 до 10: " + ", ".join(bad))
        return {k: round(v, 1) for k, v in value.items()}


class ClimateRow(CityRefRow):
    month: int = Field(ge=1, le=12)
    avg_temp_c: float = Field(ge=-60, le=60)
    precipitation_mm: float = Field(ge=0, le=5000)
    sea_temp_c: float | None = Field(None, ge=-5, le=40)


class HotelRow(CityRefRow):
    name: str = Field(min_length=1, max_length=200)
    stars: int = Field(ge=1, le=5)
    rating: float = Field(ge=0, le=10)
    price_per_night_usd: float = Field(gt=0, le=100000)
    distance_center_km: float = Field(ge=0, le=999)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    description: str = Field("", max_length=5000)
    amenities: list[str] = Field(default_factory=list)
    is_demo: bool = False

    @field_validator("amenities", mode="before")
    @classmethod
    def _split(cls, value: Any) -> Any:
        if isinstance(value, str):  # CSV: «pool|wifi» или «pool, wifi»
            return [v.strip() for v in value.replace("|", ",").split(",") if v.strip()]
        return value


class AttractionRow(CityRefRow):
    name: str = Field(min_length=1, max_length=200)
    category: str
    description: str = Field(min_length=1, max_length=5000)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    visit_duration_min: int = Field(ge=1, le=1440)
    price_usd: float = Field(0, ge=0, le=100000)
    popularity: int = Field(5, ge=1, le=10)
    opening_hours: str | None = Field(None, max_length=500)

    @model_validator(mode="before")
    @classmethod
    def _category_alias(cls, data: Any) -> Any:
        if isinstance(data, dict) and "category" not in data and "category_code" in data:
            data = {**data, "category": data["category_code"]}
        return data


MODELS: dict[str, type[_Row]] = {
    "cities": CityRow,
    "climate": ClimateRow,
    "hotels": HotelRow,
    "attractions": AttractionRow,
}

# Округление до точности колонок БД — чтобы повторный импорт тех же данных не считался изменением.
SCALES = {
    "latitude": 6,
    "longitude": 6,
    "avg_daily_cost_usd": 2,
    "flight_price_usd": 2,
    "flight_hours": 1,
    "avg_temp_c": 1,
    "precipitation_mm": 1,
    "sea_temp_c": 1,
    "rating": 1,
    "price_per_night_usd": 2,
    "distance_center_km": 2,
    "price_usd": 2,
}


@dataclass
class RowError:
    row: int
    field: str
    message: str


@dataclass
class Validated:
    rows: list[dict[str, Any]] = field(default_factory=list)  # провалидированные строки (payload задания)
    errors: list[RowError] = field(default_factory=list)


@lru_cache
def seed_city_keys() -> dict[str, tuple[str, str]]:
    """Ключи городов демо-данных (seed/cities.json): key → (ISO страны, название)."""
    path = ROOT_DIR / "seed" / "cities.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return {
        str(c["key"]): (str(c["country_iso"]).upper(), str(c["name"]))
        for c in data
        if isinstance(c, dict) and {"key", "country_iso", "name"} <= c.keys()
    }


def _pydantic_errors(row_no: int, exc: ValidationError) -> list[RowError]:
    out = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ())]
        name = loc[0] if loc else "row"
        message = FIELD_MESSAGES.get(name) if err.get("type") in RANGE_ERRORS else None
        out.append(RowError(row_no, ".".join(loc) or "row", message or translate_error(dict(err))))
    return out


def _rounded(data: dict[str, Any]) -> dict[str, Any]:
    return {k: (round(v, SCALES[k]) if k in SCALES and isinstance(v, float) else v) for k, v in data.items()}


class Lookups:
    """Справочники для проверки ссылок (загружаются один раз на файл)."""

    def __init__(self, countries, cities, categories, amenities, expert):
        self.countries: dict[str, int] = countries
        self.cities: dict[tuple[int, str], int] = cities
        self.city_ids: set[int] = set(cities.values())
        self.categories: dict[str, int] = categories
        self.amenities: set[str] = amenities
        self.expert: dict[str, int] = expert

    @classmethod
    async def load(cls, session: AsyncSession) -> "Lookups":
        countries = {c.iso_code.upper(): c.id for c in (await session.scalars(select(Country))).all()}
        cities = {(c.country_id, c.name): c.id for c in (await session.scalars(select(City))).all()}
        categories = {c.code: c.id for c in (await session.scalars(select(AttractionCategory))).all()}
        amenities = {a.code for a in (await session.scalars(select(Amenity))).all()}
        expert = {
            c.code: c.id
            for c in (await session.scalars(select(Criterion).where(Criterion.value_source == "expert"))).all()
        }
        return cls(countries, cities, categories, amenities, expert)

    def resolve_city(self, row: CityRefRow) -> tuple[int | None, str | None]:
        """id города или текст ошибки."""
        if row.city_id is not None:
            return (
                (row.city_id, None) if row.city_id in self.city_ids else (None, f"Город с id {row.city_id} не найден")
            )
        iso, name = (row.country_iso or "").upper(), row.city
        if not (iso and name) and row.city_key:
            ref = seed_city_keys().get(row.city_key)
            if ref is None:
                return None, f"Неизвестный city_key «{row.city_key}» — укажите country_iso и city"
            iso, name = ref
        if not (iso and name):
            return None, "Укажите город: country_iso и city (или city_id)"
        country_id = self.countries.get(iso)
        if country_id is None:
            return None, f"Страна с кодом {iso} не найдена"
        city_id = self.cities.get((country_id, name))
        if city_id is None:
            return None, f"Город «{name}» ({iso}) не найден"
        return city_id, None


def validate_rows(entity: str, rows: list[tuple[int, dict[str, Any]]], lookups: Lookups) -> Validated:
    model = MODELS[entity]
    result = Validated()
    seen: dict[tuple, int] = {}
    for row_no, raw in rows:
        if raw.get("__invalid__"):
            result.errors.append(RowError(row_no, "row", "Запись должна быть объектом JSON"))
            continue
        if raw.get("__extra__"):
            result.errors.append(RowError(row_no, "row", "Значений больше, чем столбцов в заголовке"))
            continue
        try:
            item = model.model_validate(raw)
        except ValidationError as exc:
            result.errors.extend(_pydantic_errors(row_no, exc))
            continue
        errors: list[RowError] = []
        data = _rounded(item.model_dump(exclude={"city_id", "country_iso", "city", "city_key", "key"}))
        if isinstance(item, CityRow):
            country_id = lookups.countries.get(item.country_iso.upper())
            if country_id is None:
                errors.append(RowError(row_no, "country_iso", f"Страна с кодом {item.country_iso.upper()} не найдена"))
            data["country_id"] = country_id
            key: tuple = (country_id, item.name)
        else:
            assert isinstance(item, CityRefRow)
            city_id, error = lookups.resolve_city(item)
            if error:
                errors.append(RowError(row_no, "city", error))
            data["city_id"] = city_id
            key = (city_id, item.month) if isinstance(item, ClimateRow) else (city_id, item.name)  # type: ignore[attr-defined]
        if isinstance(item, AttractionRow):
            category_id = lookups.categories.get(item.category)
            if category_id is None:
                errors.append(RowError(row_no, "category", f"Неизвестная категория «{item.category}»"))
            data["category_id"] = category_id
        if isinstance(item, HotelRow):
            unknown = [a for a in item.amenities if a not in lookups.amenities]
            if unknown:
                errors.append(RowError(row_no, "amenities", "Неизвестные удобства: " + ", ".join(unknown)))
            data["amenities"] = list(dict.fromkeys(item.amenities))
        if not errors and key in seen:
            errors.append(RowError(row_no, "row", f"Запись повторяет строку {seen[key]}"))
        if errors:
            result.errors.extend(errors)
            continue
        seen[key] = row_no
        result.rows.append({"row": row_no, **data})
    return result


# --- применение ---


@dataclass
class ApplyReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    attraction_ids: list[int] = field(default_factory=list)


def _differs(current: Any, new: Any) -> bool:
    if current is None or new is None:
        return current is not new
    if isinstance(new, bool) or isinstance(current, bool):
        return bool(current) != bool(new)
    if isinstance(new, int | float):
        return abs(float(current) - float(new)) > 1e-9
    return current != new


def _assign(obj: Any, values: dict[str, Any]) -> bool:
    changed = False
    for key, value in values.items():
        if _differs(getattr(obj, key), value):
            setattr(obj, key, value)
            changed = True
    return changed


CITY_FIELDS = ("latitude", "longitude", "description", "avg_daily_cost_usd", "flight_price_usd", "flight_hours")
HOTEL_FIELDS = (
    "stars",
    "rating",
    "price_per_night_usd",
    "distance_center_km",
    "latitude",
    "longitude",
    "description",
    "is_demo",
)
ATTRACTION_FIELDS = (
    "category_id",
    "description",
    "latitude",
    "longitude",
    "visit_duration_min",
    "price_usd",
    "popularity",
    "opening_hours",
)


async def apply_rows(
    session: AsyncSession, entity: str, rows: list[dict[str, Any]], lookups: Lookups, write: bool
) -> ApplyReport:
    """write=False — только подсчёт (предпросмотр): объекты не создаются, изменения откатываются вызывающим."""
    report = ApplyReport()
    if entity == "cities":
        existing = {
            (c.country_id, c.name): c
            for c in (await session.scalars(select(City).options(selectinload(City.scores)))).all()
        }
        for row in rows:
            city = existing.get((row["country_id"], row["name"]))
            values = {k: row[k] for k in CITY_FIELDS}
            if city is None:
                report.created += 1
                if write:
                    city = City(country_id=row["country_id"], name=row["name"], **values)
                    city.scores = [
                        CityScore(criterion_id=lookups.expert[code], value=v) for code, v in row["scores"].items()
                    ]
                    city.climate = []
                    session.add(city)
                continue
            changed = _assign(city, values) if write else any(_differs(getattr(city, k), v) for k, v in values.items())
            scores = {s.criterion_id: s for s in city.scores}
            for code, value in row["scores"].items():
                score = scores.get(lookups.expert[code])
                if score is None:
                    changed = True
                    if write:
                        city.scores.append(CityScore(criterion_id=lookups.expert[code], value=value))
                elif _differs(score.value, value):
                    changed = True
                    if write:
                        score.value = value  # type: ignore[assignment]
            if changed:
                report.updated += 1
            else:
                report.unchanged += 1
    elif entity == "climate":
        existing_climate = {(c.city_id, c.month): c for c in (await session.scalars(select(CityClimate))).all()}
        for row in rows:
            values = {k: row[k] for k in ("avg_temp_c", "precipitation_mm", "sea_temp_c")}
            current = existing_climate.get((row["city_id"], row["month"]))
            if current is None:
                report.created += 1
                if write:
                    session.add(CityClimate(city_id=row["city_id"], month=row["month"], **values))
            elif (
                _assign(current, values) if write else any(_differs(getattr(current, k), v) for k, v in values.items())
            ):
                report.updated += 1
            else:
                report.unchanged += 1
    elif entity == "hotels":
        amenities = {a.code: a for a in (await session.scalars(select(Amenity))).all()}
        hotels = {
            (h.city_id, h.name): h
            for h in (await session.scalars(select(Hotel).options(selectinload(Hotel.amenities)))).all()
        }
        for row in rows:
            values = {k: row[k] for k in HOTEL_FIELDS}
            hotel = hotels.get((row["city_id"], row["name"]))
            wanted = [amenities[c] for c in row["amenities"]]
            if hotel is None:
                report.created += 1
                if write:
                    hotel = Hotel(city_id=row["city_id"], name=row["name"], **values)
                    hotel.amenities = wanted
                    session.add(hotel)
                continue
            same_amenities = {a.code for a in hotel.amenities} == set(row["amenities"])
            if write:
                changed = _assign(hotel, values)
                if not same_amenities:
                    hotel.amenities = wanted
            else:
                changed = any(_differs(getattr(hotel, k), v) for k, v in values.items())
            if changed or not same_amenities:
                report.updated += 1
            else:
                report.unchanged += 1
    elif entity == "attractions":
        attractions = {(a.city_id, a.name): a for a in (await session.scalars(select(Attraction))).all()}
        new_objects: list[Attraction] = []
        for row in rows:
            values = {k: row[k] for k in ATTRACTION_FIELDS}
            attraction = attractions.get((row["city_id"], row["name"]))
            if attraction is None:
                report.created += 1
                if write:
                    attraction = Attraction(city_id=row["city_id"], name=row["name"], **values)
                    session.add(attraction)
                    new_objects.append(attraction)
                continue
            changed = (
                _assign(attraction, values)
                if write
                else any(_differs(getattr(attraction, k), v) for k, v in values.items())
            )
            if changed:
                report.updated += 1
                report.attraction_ids.append(attraction.id)
            else:
                report.unchanged += 1
        if write and new_objects:
            await session.flush()
            report.attraction_ids += [a.id for a in new_objects]
    return report
