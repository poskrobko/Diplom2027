"""Профиль предпочтений (01-domain.md §1). Из ProfileInput экспортируется shared/profile.schema.json.

Модели весов строятся из shared/criteria.json, коды категорий и удобств — из shared/reference.json,
поэтому справочники остаются единственным источником правды.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator, model_validator

from app.shared_data import (
    CriterionDef,
    amenity_codes,
    category_codes,
    city_criteria,
    hotel_criteria,
    profile_defaults,
)

_DEFAULTS = profile_defaults()

CategoryCode = Literal[category_codes()]  # type: ignore[valid-type]
AmenityCode = Literal[amenity_codes()]  # type: ignore[valid-type]
Climate = Literal["hot", "warm", "mild", "cool"]


class _WeightsBase(BaseModel):
    """Веса 0–5; хотя бы один должен быть больше 0."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _at_least_one(self) -> "_WeightsBase":
        if not any(v > 0 for v in self.model_dump().values()):
            raise ValueError("Укажите важность хотя бы одного критерия (больше 0)")
        return self


def _weights_model(name: str, title: str, defs: tuple[CriterionDef, ...]) -> type[_WeightsBase]:
    fields: dict[str, Any] = {
        c.code: (int, Field(0, ge=0, le=5, title=c.name, description=c.description)) for c in defs
    }
    model = create_model(name, __base__=_WeightsBase, **fields)
    model.__doc__ = title
    return model


CityWeights = _weights_model(
    "CityWeights", "Важность критериев города (0 — не учитывать, 5 — очень важно)", city_criteria()
)
HotelWeights = _weights_model(
    "HotelWeights", "Важность критериев отеля (0 — не учитывать, 5 — очень важно)", hotel_criteria()
)


def _unique(values: list[Any]) -> list[Any]:
    return list(dict.fromkeys(values))


class Constraints(BaseModel):
    """Жёсткие ограничения: нарушение исключает город до оценки."""

    model_config = ConfigDict(extra="ignore")

    month: int = Field(ge=1, le=12, title="Месяц поездки")
    nights: int = Field(_DEFAULTS["nights"], ge=1, le=30, title="Ночей")
    adults: int = Field(_DEFAULTS["adults"], ge=1, le=10, title="Взрослых")
    children: int = Field(_DEFAULTS["children"], ge=0, le=10, title="Детей")
    budget_byn: float | None = Field(None, ge=300, le=300000, title="Бюджет на всю группу, BYN")
    visa_free_only: bool = Field(False, title="Только без оформления визы заранее")
    max_flight_hours: float | None = Field(None, ge=1, le=24, title="Максимальное время перелёта, ч")
    preferred_climate: Climate | None = Field(None, title="Желаемый климат")
    excluded_country_ids: list[int] = Field(default_factory=list, title="Исключённые страны")

    @field_validator("budget_byn")
    @classmethod
    def _round_budget(cls, value: float | None) -> float | None:
        return None if value is None else round(value, 2)

    @field_validator("max_flight_hours")
    @classmethod
    def _round_hours(cls, value: float | None) -> float | None:
        return None if value is None else round(value, 1)

    @field_validator("excluded_country_ids")
    @classmethod
    def _unique_ids(cls, value: list[int]) -> list[int]:
        return _unique(value)


class HotelPreferences(BaseModel):
    model_config = ConfigDict(extra="ignore")

    weights: HotelWeights = Field(title="Веса критериев отеля")  # type: ignore[valid-type]
    min_stars: int | None = Field(None, ge=1, le=5, title="Минимальная звёздность")
    amenities: list[AmenityCode] = Field(default_factory=list, title="Желаемые удобства")  # type: ignore[valid-type]

    @field_validator("amenities")
    @classmethod
    def _unique_amenities(cls, value: list[str]) -> list[str]:
        return _unique(value)


class ProfileInput(BaseModel):
    """Профиль предпочтений туриста."""

    model_config = ConfigDict(extra="ignore", title="ProfileInput")

    name: str = Field(min_length=1, max_length=100, title="Название профиля")
    source: Literal["form", "text"] = Field("form", title="Источник: анкета или свободный текст")
    constraints: Constraints
    weights: CityWeights = Field(title="Веса критериев города")  # type: ignore[valid-type]
    interests_text: str = Field("", max_length=1000, title="Интересы свободным текстом")
    interest_categories: list[CategoryCode] = Field(  # type: ignore[valid-type]
        default_factory=list, title="Категории интересов"
    )
    hotel: HotelPreferences

    @field_validator("name", "interests_text")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("interest_categories")
    @classmethod
    def _unique_categories(cls, value: list[str]) -> list[str]:
        return _unique(value)

    def city_weights(self) -> dict[str, int]:
        return self.weights.model_dump()

    def hotel_weights(self) -> dict[str, int]:
        return self.hotel.weights.model_dump()


class ProfileOut(ProfileInput):
    id: int
    created_at: datetime
    updated_at: datetime


class ProfileShort(BaseModel):
    id: int
    name: str
    source: Literal["form", "text"]
    month: int
    nights: int
    updated_at: datetime


class ParseTextRequest(BaseModel):
    text: str = Field(min_length=10, max_length=1000)

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Опишите поездку подробнее (не менее 10 символов)")
        return value


class ParseResult(BaseModel):
    draft: ProfileInput
    recognized: list[str]
    notes: list[str]
    mode: Literal["llm", "fallback"]
    warning: str | None = None
