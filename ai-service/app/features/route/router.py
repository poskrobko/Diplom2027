"""POST /v1/route — маршрут по дням (флаг `route`)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.errors import InputValidationError
from app.features.route.planner import RouteItem, parse_hhmm, plan_route, plan_to_dict

router = APIRouter(tags=["route"])


class _In(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PointIn(_In):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class RouteItemIn(_In):
    id: int | str
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    duration_min: int = Field(ge=1, le=960)
    score: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    opening_hours: str | None = Field(default=None, max_length=500)


class RouteRequest(_In):
    start: PointIn
    days: int = Field(ge=1, le=31)
    day_start: str = Field(default="09:30", max_length=5)
    day_minutes: int = Field(default=480, ge=30, le=1440)
    date_from: date | None = None
    speed_kmh: float = Field(default=12.0, gt=0, le=200)
    items: list[RouteItemIn] = Field(max_length=300)
    max_per_day: int = Field(default=5, ge=1, le=20)


@router.post("/route", summary="Маршрут по дням с учётом часов работы и переходов")
def build_route(body: RouteRequest) -> dict:
    try:
        plan = plan_route(
            start=(body.start.lat, body.start.lon),
            items=[
                RouteItem(it.id, it.lat, it.lon, it.duration_min, it.score, it.opening_hours) for it in body.items
            ],
            days=body.days,
            day_start=parse_hhmm(body.day_start),
            day_minutes=body.day_minutes,
            date_from=body.date_from or date.today(),
            speed_kmh=body.speed_kmh,
            max_per_day=body.max_per_day,
        )
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc
    return plan_to_dict(plan)
