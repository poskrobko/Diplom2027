"""Структурированный вывод разбора профиля: JSON-схема для LLM, проверка формы ответа,
постобработка (обрезка диапазонов, отбрасывание неизвестных кодов, проверка обоснованности).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.fallback.keyword_parser import MONTH_NAMES

Climate = Literal["hot", "warm", "mild", "cool"]
CLIMATE_NAMES = {"hot": "жарко", "warm": "тепло", "mild": "умеренно", "cool": "прохладно"}
_CLIMATE_SYNONYMS = {
    "жарко": "hot", "жара": "hot", "hot": "hot",
    "тепло": "warm", "теплый": "warm", "warm": "warm",
    "умеренно": "mild", "умеренный": "mild", "mild": "mild",
    "прохладно": "cool", "прохладный": "cool", "cool": "cool", "cold": "cool",
}

# Диапазоны допустимых значений (01-domain.md §1).
RANGES: dict[str, tuple[float, float]] = {
    "nights": (1, 30),
    "adults": (1, 10),
    "children": (0, 10),
    "budget_byn": (300, 300_000),
    "max_flight_hours": (1, 24),
    "min_stars": (1, 5),
    "weight": (0, 5),
}


# ---------- Итоговый черновик (ответ API) ----------


class DraftConstraints(BaseModel):
    month: int | None = Field(default=None, ge=1, le=12)
    nights: int | None = Field(default=None, ge=1, le=30)
    adults: int | None = Field(default=None, ge=1, le=10)
    children: int | None = Field(default=None, ge=0, le=10)
    budget_byn: int | None = Field(default=None, ge=300, le=300_000)
    visa_free_only: bool | None = None
    max_flight_hours: float | None = Field(default=None, ge=1, le=24)
    preferred_climate: Climate | None = None


class DraftHotel(BaseModel):
    weights: dict[str, int] = Field(default_factory=dict)
    min_stars: int | None = Field(default=None, ge=1, le=5)
    amenities: list[str] = Field(default_factory=list)


class ProfileDraft(BaseModel):
    constraints: DraftConstraints = Field(default_factory=DraftConstraints)
    weights: dict[str, int] = Field(default_factory=dict)
    interests_text: str | None = Field(default=None, max_length=1000)
    interest_categories: list[str] = Field(default_factory=list)
    hotel: DraftHotel = Field(default_factory=DraftHotel)

    @model_validator(mode="after")
    def _weights_range(self) -> ProfileDraft:
        for w in (*self.weights.values(), *self.hotel.weights.values()):
            if not 0 <= w <= 5:
                raise ValueError("вес вне диапазона 0–5")
        return self


# ---------- Форма ответа LLM (до постобработки) ----------

Scalar = int | float | str | bool | None


class LLMRawProfile(BaseModel):
    """Проверка формы ответа модели: типы контейнеров строгие, скаляры — любые JSON-значения
    (их приводит и обрезает постобработка). Несоответствие формы → повторный запрос."""

    model_config = ConfigDict(extra="ignore")

    month: Scalar = None
    nights: Scalar = None
    adults: Scalar = None
    children: Scalar = None
    budget_byn: Scalar = None
    visa_free_only: Scalar = None
    max_flight_hours: Scalar = None
    preferred_climate: Scalar = None
    city_weights: dict[str, Scalar] | None = None
    interest_categories: list[Scalar] | None = None
    interests_text: Scalar = None
    hotel_weights: dict[str, Scalar] | None = None
    min_stars: Scalar = None
    amenities: list[Scalar] | None = None

    @model_validator(mode="before")
    @classmethod
    def _flatten(cls, data: Any) -> Any:
        # Допускаем и «вложенный» вид как в контракте: {"constraints": {...}, "hotel": {...}}.
        if not isinstance(data, dict):
            raise ValueError("ответ должен быть JSON-объектом")
        data = dict(data)
        constraints = data.pop("constraints", None)
        if isinstance(constraints, dict):
            for k, v in constraints.items():
                data.setdefault(k, v)
        hotel = data.pop("hotel", None)
        if isinstance(hotel, dict):
            data.setdefault("hotel_weights", hotel.get("weights"))
            data.setdefault("min_stars", hotel.get("min_stars"))
            data.setdefault("amenities", hotel.get("amenities"))
        if "weights" in data and "city_weights" not in data:
            data["city_weights"] = data.pop("weights")
        return data


def build_llm_schema(
    city_codes: list[str], hotel_codes: list[str], category_codes: list[str], amenity_codes: list[str]
) -> dict[str, Any]:
    """JSON-схема для параметра `format` Ollama (structured outputs)."""

    def nullable(schema: dict[str, Any]) -> dict[str, Any]:
        return {"anyOf": [schema, {"type": "null"}]}

    weight = {"enum": [0, 1, 2, 3, 4, 5]}

    def weights_obj(codes: list[str]) -> dict[str, Any]:
        # Ключи весов необязательны: модель выводит только упомянутые критерии —
        # это вдвое сокращает ответ (и задержку на CPU) по сравнению с полным списком null.
        return {
            "type": "object",
            "properties": {c: weight for c in codes},
            "additionalProperties": False,
        }

    props: dict[str, Any] = {
        "month": {"enum": [*range(1, 13), None]},
        "nights": nullable({"type": "integer"}),
        "adults": nullable({"type": "integer"}),
        "children": nullable({"type": "integer"}),
        "budget_byn": nullable({"type": "number"}),
        "visa_free_only": nullable({"type": "boolean"}),
        "max_flight_hours": nullable({"type": "number"}),
        "preferred_climate": {"enum": ["hot", "warm", "mild", "cool", None]},
        "city_weights": weights_obj(city_codes),
        "interest_categories": {"type": "array", "items": {"enum": category_codes}},
        "interests_text": nullable({"type": "string"}),
        "hotel_weights": weights_obj(hotel_codes),
        "min_stars": {"enum": [1, 2, 3, 4, 5, None]},
        "amenities": {"type": "array", "items": {"enum": amenity_codes}},
    }
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


# ---------- Постобработка ----------


@dataclass
class Allowed:
    city: list[str]
    hotel: list[str]
    categories: list[str]
    amenities: list[str]
    criteria_names: dict[str, str] = field(default_factory=dict)  # код → название для заметок
    category_names: dict[str, str] = field(default_factory=dict)


_NUMBER_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def _to_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        m = _NUMBER_RE.search(value.replace(" ", "").replace(" ", ""))
        if m:
            return float(m.group(0).replace(",", "."))
    return None


def _to_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"true", "да", "yes", "1"}:
            return True
        if v in {"false", "нет", "no", "0"}:
            return False
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return None


# Проверка обоснованности: числовые/категориальные значения LLM, для которых в тексте нет опоры,
# отбрасываются (защита от «выдумывания»).
_GROUNDING: dict[str, re.Pattern[str]] = {
    "budget_byn": re.compile(r"\d|тысяч|тыщ|сот(?:ен|ня|ни)|руб|\bbr\b|byn|долл|бакс|евро|\$|€|usd|eur", re.IGNORECASE),
    "max_flight_hours": re.compile(r"час|\bч\b", re.IGNORECASE),
    "children": re.compile(r"дет|реб[её]н|сын|доч|малыш|младен|школьн|подрост|детск|семь", re.IGNORECASE),
    "visa_free_only": re.compile(r"виз|шенген", re.IGNORECASE),
    "min_stars": re.compile(r"зв[её]зд|\*|люкс|роскош|премиал", re.IGNORECASE),
}


@dataclass
class FinalizeResult:
    draft: ProfileDraft
    recognized: list[str]
    notes: list[str]


def finalize(raw: LLMRawProfile, allowed: Allowed, source_text: str, *, grounding: bool) -> FinalizeResult:
    notes: list[str] = []
    c: dict[str, Any] = {}

    def clamp_int(name: str, label: str) -> int | None:
        num = _to_number(getattr(raw, name))
        if num is None:
            if getattr(raw, name) not in (None, ""):
                notes.append(f"{label}: значение не распознано и отброшено")
            return None
        lo, hi = RANGES[name]
        value = round(num)
        if value < lo or value > hi:
            clamped = int(min(max(value, lo), hi))
            notes.append(f"{label}: {value:g} вне диапазона {lo:g}–{hi:g}, принято {clamped}")
            return clamped
        return int(value)

    month_num = _to_number(raw.month)
    if month_num is not None:
        if month_num == round(month_num) and 1 <= month_num <= 12:
            c["month"] = int(month_num)
        else:
            notes.append(f"Месяц: значение {month_num:g} недопустимо и отброшено")
    c["nights"] = clamp_int("nights", "Ночей")
    c["adults"] = clamp_int("adults", "Взрослых")
    c["children"] = clamp_int("children", "Детей")
    c["budget_byn"] = clamp_int("budget_byn", "Бюджет")
    flight = _to_number(raw.max_flight_hours)
    if flight is not None:
        lo, hi = RANGES["max_flight_hours"]
        c["max_flight_hours"] = round(min(max(flight, lo), hi), 1)
        if not lo <= flight <= hi:
            notes.append(f"Перелёт: {flight:g} ч вне диапазона 1–24, принято {c['max_flight_hours']:g}")
    c["visa_free_only"] = _to_bool(raw.visa_free_only)
    climate = raw.preferred_climate
    if isinstance(climate, str) and climate.strip():
        code = _CLIMATE_SYNONYMS.get(climate.strip().lower())
        if code is None:
            notes.append(f"Климат «{climate}» не распознан и отброшен")
        c["preferred_climate"] = code

    hotel_min_stars = None
    stars_num = _to_number(raw.min_stars)
    if stars_num is not None:
        lo, hi = RANGES["min_stars"]
        hotel_min_stars = int(min(max(round(stars_num), lo), hi))
        if not lo <= stars_num <= hi:
            notes.append(f"Звёздность: {stars_num:g} вне диапазона 1–5, принято {hotel_min_stars}")

    if grounding:
        for key, pattern in _GROUNDING.items():
            present = (hotel_min_stars if key == "min_stars" else c.get(key)) not in (None, 0, False)
            if key == "visa_free_only":
                present = c.get(key) is not None
            if present and not pattern.search(source_text):
                notes.append(f"Поле «{key}» не подтверждается текстом и отброшено")
                if key == "min_stars":
                    hotel_min_stars = None
                else:
                    c[key] = None

    def clean_weights(raw_weights: dict[str, Scalar] | None, codes: list[str], label: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for code, value in (raw_weights or {}).items():
            if code not in codes:
                if value is not None:
                    notes.append(f"{label}: неизвестный код «{code}» отброшен")
                continue
            num = _to_number(value)
            if num is None:
                continue
            w = int(min(max(round(num), 0), 5))
            if w != num:
                notes.append(f"{label} «{code}»: {num:g} приведён к {w}")
            out[code] = w
        return out

    def clean_codes(values: list[Scalar] | None, codes: list[str], label: str) -> list[str]:
        out: list[str] = []
        for v in values or []:
            code = str(v).strip() if v is not None else ""
            if code in codes:
                if code not in out:
                    out.append(code)
            elif code:
                notes.append(f"{label}: неизвестный код «{code}» отброшен")
        return out

    weights = clean_weights(raw.city_weights, allowed.city, "Вес критерия")
    hotel_weights = clean_weights(raw.hotel_weights, allowed.hotel, "Вес критерия отеля")
    categories = clean_codes(raw.interest_categories, allowed.categories, "Категория")
    amenities = clean_codes(raw.amenities, allowed.amenities, "Удобство")
    interests = raw.interests_text if isinstance(raw.interests_text, str) else None
    interests = (interests or "").strip()[:1000] or None

    draft = ProfileDraft(
        constraints=DraftConstraints(**{k: v for k, v in c.items() if v is not None}),
        weights=weights,
        interests_text=interests,
        interest_categories=categories,
        hotel=DraftHotel(weights=hotel_weights, min_stars=hotel_min_stars, amenities=amenities),
    )
    recognized = recognized_fields(draft)
    return FinalizeResult(draft=draft, recognized=recognized, notes=notes)


def recognized_fields(draft: ProfileDraft) -> list[str]:
    out = [f"constraints.{k}" for k, v in draft.constraints.model_dump().items() if v is not None]
    out += [f"weights.{k}" for k in draft.weights]
    if draft.interests_text:
        out.append("interests_text")
    if draft.interest_categories:
        out.append("interest_categories")
    out += [f"hotel.weights.{k}" for k in draft.hotel.weights]
    if draft.hotel.min_stars is not None:
        out.append("hotel.min_stars")
    if draft.hotel.amenities:
        out.append("hotel.amenities")
    return out


def summary_notes(draft: ProfileDraft, allowed: Allowed) -> list[str]:
    """Человекочитаемые заметки о распознанном (для ответа LLM-режима)."""
    c = draft.constraints
    notes: list[str] = []
    if c.month:
        notes.append(f"Месяц поездки: {MONTH_NAMES[c.month]} ({c.month})")
    if c.nights:
        notes.append(f"Ночей: {c.nights}")
    if c.adults:
        notes.append(f"Взрослых: {c.adults}")
    if c.children is not None:
        notes.append(f"Детей: {c.children}")
    if c.budget_byn:
        notes.append(f"Бюджет: до {c.budget_byn} руб.")
    if c.visa_free_only is True:
        notes.append("Только страны без визы")
    if c.max_flight_hours:
        notes.append(f"Перелёт не дольше {c.max_flight_hours:g} ч")
    if c.preferred_climate:
        notes.append(f"Климат: {CLIMATE_NAMES[c.preferred_climate]}")
    important = [allowed.criteria_names.get(k, k) for k, w in draft.weights.items() if w >= 4]
    if important:
        notes.append("Важно: " + ", ".join(important))
    if draft.interest_categories:
        names = allowed.category_names
        notes.append("Интересы: " + ", ".join(names.get(k, k) for k in draft.interest_categories))
    if not c.budget_byn:
        notes.append("Бюджет не указан")
    return notes
