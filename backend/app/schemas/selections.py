"""Схемы подборок (сохранённый результат: город + отель + достопримечательности)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.catalog import AttractionOut, CityShort, HotelOut
from app.schemas.common import CityRef
from app.schemas.recommendations import EstimatedCost


class SelectionInput(BaseModel):
    run_id: int
    city_id: int
    hotel_id: int | None = None
    attraction_ids: list[int] = Field(default_factory=list, max_length=30)
    title: str | None = Field(None, max_length=200)

    @field_validator("attraction_ids")
    @classmethod
    def _unique(cls, value: list[int]) -> list[int]:
        return list(dict.fromkeys(value))

    @field_validator("title")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class SelectionAttractionOut(BaseModel):
    attraction: AttractionOut
    position: int
    match_score: float | None


class SelectionOut(BaseModel):
    id: int
    title: str
    city: CityShort
    hotel: HotelOut | None
    attractions: list[SelectionAttractionOut]
    month: int
    nights: int
    travelers: int
    city_score: float | None
    hotel_score: float | None
    estimated_cost: EstimatedCost
    explanation: str
    created_at: datetime
    run_id: int | None


class SelectionShort(BaseModel):
    id: int
    title: str
    city: CityRef
    hotel_name: str | None
    month: int
    nights: int
    created_at: datetime
