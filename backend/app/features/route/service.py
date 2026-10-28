"""Маршрут по дням (контракт 08 §4): данные собирает сервер, расписание строит ИИ-сервис (/v1/route).

Маршрут можно сохранить вместе с подборкой (selection_route_items: день, позиция, время прихода и
ухода, переход).
"""

from datetime import date, time
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError
from app.errors import ai_unavailable, not_found, validation_failed, validation_fields
from app.models import Attraction, City, Selection, User
from app.models.diploma import SelectionRouteItem
from app.services.city_recommendation import recommend_in_city
from app.services.profiles import snapshot_to_input
from app.services.recommendation import get_user_run

MAX_DAYS = 14
CANDIDATES = 20
DAY_START = "09:30"
DAY_MINUTES = 480
SPEED_KMH = 12
MAX_PER_DAY = 5

REASONS = {
    "closed": "Закрыто в дни поездки",
    "no_time": "Не хватило времени в днях поездки",
    "no_coordinates": "Нет координат",
}


class RouteRequest(BaseModel):
    hotel_id: int | None = None
    attraction_ids: list[int] | None = Field(None, max_length=40)
    date_from: date | None = None

    @field_validator("attraction_ids")
    @classmethod
    def _unique(cls, value: list[int] | None) -> list[int] | None:
        return None if value is None else list(dict.fromkeys(value))


def default_date_from(month: int, today: date | None = None) -> date:
    """Ближайшее начало поездки в месяце профиля: сегодня (если месяц текущий) или 1-е число месяца."""
    today = today or date.today()
    if month == today.month:
        return today
    year = today.year if month > today.month else today.year + 1
    return date(year, month, 1)


def _f(value) -> float | None:
    return None if value is None else float(value)


async def _city(session: AsyncSession, city_id: int) -> City:
    city = await session.scalar(
        select(City).where(City.id == city_id).options(selectinload(City.hotels), selectinload(City.attractions))
    )
    if city is None:
        raise not_found("Город не найден")
    return city


async def build_route(
    session: AsyncSession, ai: AIClient, user: User, run_id: int, city_id: int, body: RouteRequest
) -> dict[str, Any]:
    # 404, если города нет в результатах запуска; заодно — баллы достопримечательностей по интересам.
    details = await recommend_in_city(session, ai, user, run_id, city_id, strict=False)
    run = await get_user_run(session, user, run_id)
    profile = snapshot_to_input(run.profile_snapshot)
    city = await _city(session, city_id)

    hotel = None
    if body.hotel_id is not None:
        hotel = next((h for h in city.hotels if h.id == body.hotel_id and not h.is_archived), None)
        if hotel is None:
            raise validation_failed({"hotel_id": "Отель не найден в выбранном городе"})
    active = {a.id: a for a in city.attractions if not a.is_archived}
    if body.attraction_ids is not None:
        missing = [i for i in body.attraction_ids if i not in active]
        if missing:
            raise validation_failed(
                {
                    "attraction_ids": "Достопримечательности не найдены в выбранном городе: "
                    + ", ".join(map(str, missing))
                }
            )
        chosen = [active[i] for i in body.attraction_ids]
    else:  # кандидаты — лучшие по соответствию интересам
        ranked = sorted(active.values(), key=lambda a: (-details.attraction_scores.get(a.id, 0.0), a.id))
        chosen = ranked[:CANDIDATES]

    if hotel is not None and hotel.latitude is not None and hotel.longitude is not None:
        start = {"lat": float(hotel.latitude), "lon": float(hotel.longitude), "name": hotel.name}
    else:
        start = {"lat": float(city.latitude), "lon": float(city.longitude), "name": f"Центр города {city.name}"}
    days = min(profile.constraints.nights, MAX_DAYS)
    date_from = body.date_from or default_date_from(profile.constraints.month)

    with_coords = [a for a in chosen if a.latitude is not None and a.longitude is not None]
    unscheduled: list[dict[str, Any]] = [
        {"id": a.id, "reason": "no_coordinates"} for a in chosen if a not in with_coords
    ]
    result: dict[str, Any] = {"days": [], "unscheduled": [], "total_score": 0.0, "algorithm": None}
    if with_coords:
        payload = {
            "start": {"lat": start["lat"], "lon": start["lon"]},
            "days": days,
            "day_start": DAY_START,
            "day_minutes": DAY_MINUTES,
            "date_from": date_from.isoformat(),
            "speed_kmh": SPEED_KMH,
            "items": [
                {
                    "id": a.id,
                    "lat": float(a.latitude),  # type: ignore[arg-type]
                    "lon": float(a.longitude),  # type: ignore[arg-type]
                    "duration_min": a.visit_duration_min,
                    "score": round(details.attraction_scores.get(a.id, 0.0), 4),
                    "opening_hours": a.opening_hours,
                }
                for a in with_coords
            ],
            "max_per_day": MAX_PER_DAY,
        }
        try:
            result = await ai.route(payload, user_id=user.id)
        except AIServiceError as exc:
            raise ai_unavailable(
                "Интеллектуальный сервис недоступен: построение маршрута невозможно, повторите попытку позже"
            ) from exc
    try:
        return _present(result, unscheduled, active, start, hotel, run_id, city_id, date_from, days)
    except (KeyError, TypeError, ValueError) as exc:
        raise ai_unavailable("Интеллектуальный сервис вернул некорректный маршрут") from exc


def _attraction_view(a: Attraction) -> dict[str, Any]:
    return {
        "name": a.name,
        "category": a.category.code,
        "category_name": a.category.name,
        "lat": _f(a.latitude),
        "lon": _f(a.longitude),
        "duration_min": a.visit_duration_min,
        "opening_hours": a.opening_hours,
    }


def _present(
    result: dict[str, Any],
    local_unscheduled: list[dict[str, Any]],
    attractions: dict[int, Attraction],
    start: dict[str, Any],
    hotel,
    run_id: int,
    city_id: int,
    date_from: date,
    days: int,
) -> dict[str, Any]:
    out_days = []
    for d in result.get("days", []):
        items = [
            {
                "id": int(i["id"]),
                **_attraction_view(attractions[int(i["id"])]),
                "arrive": i["arrive"],
                "depart": i["depart"],
                "travel_min": int(i.get("travel_min", 0)),
                "wait_min": int(i.get("wait_min", 0)),
            }
            for i in d.get("items", [])
        ]
        out_days.append(
            {
                "day": int(d["day"]),
                "date": d.get("date"),
                "weekday": d.get("weekday"),
                "items": items,
                "travel_min": int(d.get("travel_min", sum(i["travel_min"] for i in items))),
                "visit_min": int(d.get("visit_min", 0)),
                "free_min": int(d.get("free_min", 0)),
            }
        )
    unscheduled = []
    for u in [*local_unscheduled, *result.get("unscheduled", [])]:
        a = attractions[int(u["id"])]
        unscheduled.append(
            {
                "id": a.id,
                "name": a.name,
                "lat": _f(a.latitude),
                "lon": _f(a.longitude),
                "reason": u["reason"],
                "reason_text": REASONS.get(u["reason"], "Не удалось включить в маршрут"),
            }
        )
    return {
        "run_id": run_id,
        "city_id": city_id,
        "hotel": None
        if hotel is None
        else {"id": hotel.id, "name": hotel.name, "lat": _f(hotel.latitude), "lon": _f(hotel.longitude)},
        "start": start,
        "date_from": date_from.isoformat(),
        "days_count": days,
        "days": out_days,
        "unscheduled": unscheduled,
        "total_score": float(result.get("total_score", 0.0)),
        "algorithm": result.get("algorithm"),
    }


# --- маршрут в подборке ---


class _SavedItem(BaseModel):
    id: int
    arrive: time
    depart: time
    travel_min: int = Field(0, ge=0, le=1440)


class _SavedDay(BaseModel):
    day: int = Field(ge=1, le=MAX_DAYS)
    items: list[_SavedItem] = Field(default_factory=list, max_length=20)


class _SavedRoute(BaseModel):
    days: list[_SavedDay] = Field(max_length=MAX_DAYS)


async def save_selection_route(session: AsyncSession, selection: Selection, route: Any) -> None:
    try:
        parsed = _SavedRoute.model_validate(route)
    except ValidationError as exc:
        fields = {f"route.{k}": v for k, v in validation_fields(list(exc.errors())).items()}
        raise validation_failed(fields) from None
    if len({d.day for d in parsed.days}) != len(parsed.days):
        raise validation_failed({"route.days": "Дни маршрута повторяются"})
    ids = {i.id for d in parsed.days for i in d.items}
    found = set(
        (
            await session.scalars(
                select(Attraction.id).where(
                    Attraction.id.in_(ids), Attraction.city_id == selection.city_id, Attraction.is_archived.is_(False)
                )
            )
        ).all()
    )
    missing = sorted(ids - found)
    if missing:
        raise validation_failed(
            {"route": "Достопримечательности маршрута не найдены в городе подборки: " + ", ".join(map(str, missing))}
        )
    for d in parsed.days:
        for pos, item in enumerate(d.items, start=1):
            if item.depart < item.arrive:
                raise validation_failed({f"route.days.{d.day}.items.{pos}": "Время ухода раньше времени прихода"})
    await session.execute(delete(SelectionRouteItem).where(SelectionRouteItem.selection_id == selection.id))
    for d in parsed.days:
        for pos, item in enumerate(d.items, start=1):
            session.add(
                SelectionRouteItem(
                    selection_id=selection.id,
                    day_no=d.day,
                    position=pos,
                    attraction_id=item.id,
                    arrive_time=item.arrive,
                    depart_time=item.depart,
                    travel_min=item.travel_min,
                )
            )


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


async def selection_route_view(session: AsyncSession, selection_id: int) -> dict[str, Any] | None:
    rows = (
        await session.scalars(
            select(SelectionRouteItem)
            .where(SelectionRouteItem.selection_id == selection_id)
            .order_by(SelectionRouteItem.day_no, SelectionRouteItem.position)
        )
    ).all()
    if not rows:
        return None
    attractions = {
        a.id: a
        for a in (
            await session.scalars(select(Attraction).where(Attraction.id.in_({r.attraction_id for r in rows})))
        ).all()
    }
    days: dict[int, list[SelectionRouteItem]] = {}
    for r in rows:
        days.setdefault(r.day_no, []).append(r)
    return {
        "days": [
            {
                "day": day,
                "items": [
                    {
                        "id": r.attraction_id,
                        **_attraction_view(attractions[r.attraction_id]),
                        "arrive": r.arrive_time.strftime("%H:%M"),
                        "depart": r.depart_time.strftime("%H:%M"),
                        "travel_min": r.travel_min,
                    }
                    for r in items
                ],
                "travel_min": sum(r.travel_min for r in items),
                "visit_min": sum(_minutes(r.depart_time) - _minutes(r.arrive_time) for r in items),
            }
            for day, items in sorted(days.items())
        ]
    }
