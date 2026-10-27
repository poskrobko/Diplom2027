"""Схемы подбора: уровень 1 (направления) и уровень 2 (отели и достопримечательности)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.catalog import AttractionOut, CityShort, HotelOut
from app.schemas.common import CityRef


class RecommendationRequest(BaseModel):
    profile_id: int


class CriterionWeight(BaseModel):
    code: str
    name: str
    direction: Literal["max", "min"]
    weight: float


class CriterionValue(BaseModel):
    criterion_code: str
    raw_value: float
    display_value: str
    normalized_value: float
    weight: float
    contribution: float


class CityResult(BaseModel):
    rank: int
    score: float
    city: CityRef
    values: list[CriterionValue]
    strengths: list[str]
    weaknesses: list[str]


class ExcludedCity(BaseModel):
    city: CityRef
    reason_code: str
    reason_text: str


class RecommendationResponse(BaseModel):
    run_id: int
    method: str
    method_name: str
    created_at: datetime
    profile: dict[str, Any]
    criteria: list[CriterionWeight]
    results: list[CityResult]
    excluded: list[ExcludedCity]
    explanation: str
    explanation_mode: Literal["template", "llm"] = "template"
    warnings: list[str]


class RunShort(BaseModel):
    run_id: int
    created_at: datetime
    method: str
    profile_name: str
    top_city: CityRef | None


class HotelResult(BaseModel):
    rank: int
    score: float
    hotel: HotelOut
    values: list[CriterionValue]


class AttractionResult(BaseModel):
    attraction: AttractionOut
    score: float
    similarity: float | None
    category_match: bool


class EstimatedCost(BaseModel):
    flight: int
    lodging: int
    daily: int
    total: int


class CityRecommendationResponse(BaseModel):
    city: CityShort
    hotels: list[HotelResult]
    hotel_criteria: list[CriterionWeight]
    attractions: list[AttractionResult]
    estimated_cost: EstimatedCost
    warnings: list[str]
