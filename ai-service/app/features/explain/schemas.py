"""Вход и выход POST /v1/explain."""

from __future__ import annotations

from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.meta import Meta


class _In(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ExplainFactor(_In):
    """Сильный или слабый критерий города: название и (необязательно) значение для показа."""

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    value: float | None = Field(default=None, allow_inf_nan=False)
    display: str | None = Field(default=None, max_length=100)  # например «1 450 ⟨знак рубля⟩» или «9 из 10»


class ExplainCity(_In):
    id: int | str
    name: str = Field(min_length=1, max_length=200)
    country: str | None = Field(default=None, max_length=200)
    rank: int = Field(ge=1)
    score: float = Field(allow_inf_nan=False)
    strengths: list[ExplainFactor] = Field(default_factory=list, max_length=11)
    weaknesses: list[ExplainFactor] = Field(default_factory=list, max_length=11)

    @field_validator("strengths", "weaknesses", mode="before")
    @classmethod
    def _names_to_factors(cls, v: object) -> object:
        # Сервер может передать просто названия критериев: ["Пляжный отдых", ...].
        if isinstance(v, list):
            return [{"code": x, "name": x} if isinstance(x, str) else x for x in v]
        return v


class ExplainExcluded(_In):
    reason: str = Field(min_length=1, max_length=300)  # текст причины на русском
    count: int = Field(ge=0)
    cities: list[str] = Field(default_factory=list, max_length=100)


class ImportantCriterion(_In):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    weight: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ExplainProfile(_In):
    month: int | None = Field(default=None, ge=1, le=12)
    nights: int | None = Field(default=None, ge=1, le=60)
    adults: int | None = Field(default=None, ge=0, le=20)
    children: int | None = Field(default=None, ge=0, le=20)
    budget_byn: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    visa_free_only: bool | None = None
    max_flight_hours: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    preferred_climate: str | None = Field(default=None, max_length=20)
    interests_text: str | None = Field(default=None, max_length=1000)
    constraints: list[str] = Field(default_factory=list, max_length=20)  # готовые формулировки ограничений
    important: list[ImportantCriterion] = Field(default_factory=list, max_length=20)
    important_criteria: list[str] = Field(default_factory=list, max_length=20)  # только названия

    @model_validator(mode="after")
    def _merge_important(self) -> ExplainProfile:
        known = {i.name for i in self.important}
        for name in self.important_criteria:
            if name not in known:
                self.important.append(ImportantCriterion(code=name, name=name))
                known.add(name)
        return self


class ExplainRequest(_In):
    method: str = Field(default="topsis", max_length=32)
    method_name: str | None = Field(default=None, max_length=100)
    cities: list[ExplainCity] = Field(min_length=1, max_length=5, validation_alias=AliasChoices("cities", "top"))
    excluded: list[ExplainExcluded] = Field(default_factory=list, max_length=20)
    profile: ExplainProfile = Field(default_factory=ExplainProfile)
    # Названия всех городов справочника (необязательно): упоминание любого из них, кроме входных,
    # считается выдуманным фактом. Дополняет встроенный список известных городов.
    known_cities: list[str] = Field(default_factory=list, max_length=500)
    # Шаблонное обоснование сервера (необязательно): если задано, используется как резервный текст.
    template: str | None = Field(default=None, max_length=5000)


class ExplainResponse(BaseModel):
    text: str
    mode: Literal["llm", "template"]
    meta: Meta
