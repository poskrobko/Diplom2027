"""Pydantic-схемы запросов и ответов API (контракт 04-ai-service-api.md)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.meta import Meta
from app.services.profile_schema import ProfileDraft

AltId = int | str
Code = str


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------- health / methods ----------


class ModelHealth(BaseModel):
    provider: str
    model: str
    available: bool
    breaker: str
    dim: int | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    edition: str
    methods: list[str]
    llm: ModelHealth
    embeddings: ModelHealth


class MethodInfo(BaseModel):
    code: str
    name: str
    description: str


# ---------- rank ----------


class CriterionIn(_Strict):
    code: Code = Field(min_length=1, max_length=64)
    weight: float = Field(ge=0, allow_inf_nan=False)
    direction: Literal["min", "max"]


class AlternativeIn(_Strict):
    id: AltId
    values: dict[Code, float | None]


class RankRequest(_Strict):
    method: str = Field(min_length=1, max_length=32)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=50)
    alternatives: list[AlternativeIn] = Field(min_length=1, max_length=2000)


# ---------- embed ----------


class EmbedItemIn(_Strict):
    id: AltId
    text: str = Field(max_length=8000)


class EmbedRequest(_Strict):
    items: list[EmbedItemIn] = Field(min_length=1, max_length=64)


class EmbedVector(BaseModel):
    id: AltId
    vector: list[float]
    source_hash: str


class EmbedFailed(BaseModel):
    id: AltId
    reason: str


class EmbedResponse(BaseModel):
    model: str
    dim: int
    vectors: list[EmbedVector]
    failed: list[EmbedFailed]
    meta: Meta


# ---------- match ----------


class MatchItemIn(_Strict):
    id: AltId
    vector: list[float] | None = Field(default=None, max_length=8192)
    text: str | None = Field(default=None, max_length=8000)


class MatchGroupIn(_Strict):
    id: AltId
    items: list[MatchItemIn] = Field(default_factory=list, max_length=1000)


class MatchGroupsRequest(_Strict):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=50)
    groups: list[MatchGroupIn] = Field(max_length=1000)


class MatchItemsRequest(_Strict):
    query: str = Field(min_length=1, max_length=1000)
    items: list[MatchItemIn] = Field(max_length=5000)


class ItemSimilarity(BaseModel):
    id: AltId
    similarity: float


class GroupScore(BaseModel):
    id: AltId
    score: float
    top_items: list[ItemSimilarity]


class MatchGroupsResponse(BaseModel):
    scores: list[GroupScore]
    mode: Literal["embeddings", "fallback"]
    meta: Meta


class MatchItemsResponse(BaseModel):
    scores: list[ItemSimilarity]
    mode: Literal["embeddings", "fallback"]
    meta: Meta


# ---------- profile/parse ----------


class RefCriterionIn(_Strict):
    code: Code = Field(min_length=1, max_length=64)
    name: str = Field(default="", max_length=200)
    level: Literal["city", "hotel"] = "city"


class RefCodeIn(_Strict):
    code: Code = Field(min_length=1, max_length=64)
    name: str = Field(default="", max_length=200)


class ParseRequest(_Strict):
    text: str = Field(min_length=1, max_length=1000)
    today: date | None = None
    criteria: list[RefCriterionIn] | None = Field(default=None, max_length=100)
    categories: list[RefCodeIn] | None = Field(default=None, max_length=100)
    amenities: list[RefCodeIn] | None = Field(default=None, max_length=100)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("текст не должен быть пустым")
        return v.strip()


class ParseResponse(BaseModel):
    draft: ProfileDraft
    recognized: list[str]
    notes: list[str]
    meta: Meta


# ---------- диплом: сводный рейтинг, МАИ, чувствительность ----------


class ConsensusRequest(_Strict):
    methods: list[str] | None = Field(default=None, min_length=1, max_length=10)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=50)
    alternatives: list[AlternativeIn] = Field(min_length=1, max_length=2000)


class SensitivityRequest(_Strict):
    method: str = Field(default="topsis", min_length=1, max_length=32)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=50)
    alternatives: list[AlternativeIn] = Field(min_length=1, max_length=2000)
    step: float = Field(default=0.01, gt=0, le=0.5)


class AhpMatrixIn(_Strict):
    code: Code = Field(min_length=1, max_length=64)
    items: list[Code] = Field(min_length=1, max_length=9)
    upper: list[list[float]] = Field(default_factory=list, max_length=9)

    @field_validator("items")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("элементы матрицы не должны повторяться")
        return v


class AhpHierarchyIn(_Strict):
    groups: dict[Code, list[Code]] = Field(default_factory=dict, max_length=9)  # пусто — без иерархии


class AhpRequest(_Strict):
    matrices: list[AhpMatrixIn] = Field(min_length=1, max_length=20)
    hierarchy: AhpHierarchyIn | None = None
