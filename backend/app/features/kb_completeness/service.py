"""Полнота базы знаний по городам: 8 проверок контракта 08 §9, процент = доля пройденных проверок."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models import Attraction, City, Criterion
from app.services.embeddings import is_up_to_date
from app.services.formatting import plural
from app.services.presenters import city_ref

MIN_HOTELS = 3
MIN_ATTRACTIONS = 8
MIN_DESCRIPTION = 100
CHECKS = (
    "climate_missing",
    "scores_missing",
    "hotels_few",
    "attractions_few",
    "coordinates_missing",
    "opening_hours_missing",
    "embeddings_stale",
    "description_short",
)
CHECK_NAMES = {
    "climate_missing": "Климат за 12 месяцев",
    "scores_missing": "Все экспертные оценки",
    "hotels_few": f"Не менее {MIN_HOTELS} отелей",
    "attractions_few": f"Не менее {MIN_ATTRACTIONS} достопримечательностей",
    "coordinates_missing": "Координаты у всех объектов",
    "opening_hours_missing": "Часы работы у музеев",
    "embeddings_stale": "Актуальные векторы достопримечательностей",
    "description_short": f"Описание не короче {MIN_DESCRIPTION} символов",
}


def _n(n: int, one: str, few: str, many: str) -> str:
    return f"{n} {plural(n, one, few, many)}"


def city_issues(city: City, expert: dict[int, str], model: str) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    months = {c.month for c in city.climate}
    if len(months) < 12:
        issues.append(
            {"code": "climate_missing", "text": f"Нет климата за {_n(12 - len(months), 'месяц', 'месяца', 'месяцев')}"}
        )
    have = {s.criterion_id for s in city.scores}
    missing = [name for cid, name in expert.items() if cid not in have]
    if missing:
        issues.append({"code": "scores_missing", "text": "Нет экспертных оценок: " + ", ".join(missing)})
    hotels = [h for h in city.hotels if not h.is_archived]
    if len(hotels) < MIN_HOTELS:
        issues.append({"code": "hotels_few", "text": f"Отелей {len(hotels)} из {MIN_HOTELS} необходимых"})
    attractions = [a for a in city.attractions if not a.is_archived]
    if len(attractions) < MIN_ATTRACTIONS:
        issues.append(
            {
                "code": "attractions_few",
                "text": f"Достопримечательностей {len(attractions)} из {MIN_ATTRACTIONS} необходимых",
            }
        )
    no_coords = [o for o in (*hotels, *attractions) if o.latitude is None or o.longitude is None]
    if no_coords:
        issues.append(
            {
                "code": "coordinates_missing",
                "text": f"Нет координат у {_n(len(no_coords), 'объекта', 'объектов', 'объектов')}",
            }
        )
    museums = [a for a in attractions if a.category.code == "museum" and not (a.opening_hours or "").strip()]
    if museums:
        issues.append(
            {
                "code": "opening_hours_missing",
                "text": "Нет часов работы у музеев: " + ", ".join(a.name for a in museums),
            }
        )
    stale = [a for a in attractions if not is_up_to_date(a, a.embedding, model)]
    if stale:
        count = _n(len(stale), "достопримечательности", "достопримечательностей", "достопримечательностей")
        issues.append({"code": "embeddings_stale", "text": f"Векторы отсутствуют или устарели у {count}"})
    if len((city.description or "").strip()) < MIN_DESCRIPTION:
        issues.append({"code": "description_short", "text": f"Описание короче {MIN_DESCRIPTION} символов"})
    return issues


async def completeness(session: AsyncSession) -> dict[str, Any]:
    model = get_settings().embed_model
    expert = {
        c.id: c.name
        for c in (
            await session.scalars(
                select(Criterion)
                .where(Criterion.value_source == "expert", Criterion.is_active.is_(True))
                .order_by(Criterion.sort_order)
            )
        ).all()
    }
    cities = (
        await session.scalars(
            select(City)
            .where(City.is_archived.is_(False))
            .options(
                selectinload(City.country),
                selectinload(City.climate),
                selectinload(City.scores),
                selectinload(City.hotels),
                selectinload(City.attractions).selectinload(Attraction.embedding),
            )
            .order_by(City.name, City.id)
        )
    ).all()
    items = []
    by_code = dict.fromkeys(CHECKS, 0)
    for city in cities:
        if city.country.is_archived:
            continue
        issues = city_issues(city, expert, model)
        for issue in issues:
            by_code[issue["code"]] += 1
        items.append(
            {
                "city": city_ref(city).model_dump(),
                "percent": round(100 * (len(CHECKS) - len(issues)) / len(CHECKS)),
                "issues": issues,
            }
        )
    items.sort(key=lambda i: (i["percent"], i["city"]["name"]))
    total = len(items)
    return {
        "cities": items,
        "summary": {
            "cities": total,
            "complete": sum(1 for i in items if not i["issues"]),
            "average_percent": round(sum(i["percent"] for i in items) / total) if total else 100,
            "checks": [{"code": c, "name": CHECK_NAMES[c], "failed": by_code[c]} for c in CHECKS],
        },
    }
