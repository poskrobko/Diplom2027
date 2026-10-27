"""Чтение машиночитаемых справочников из каталога shared/ (единый источник правды)."""

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.config import SHARED_DIR


@dataclass(frozen=True)
class CriterionDef:
    code: str
    name: str
    description: str
    level: str
    direction: str
    value_source: str
    sort_order: int


def _load(name: str) -> Any:
    with (SHARED_DIR / name).open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache
def criteria_defs() -> tuple[CriterionDef, ...]:
    return tuple(CriterionDef(**item) for item in _load("criteria.json"))


def city_criteria() -> tuple[CriterionDef, ...]:
    return tuple(c for c in criteria_defs() if c.level == "city")


def hotel_criteria() -> tuple[CriterionDef, ...]:
    return tuple(c for c in criteria_defs() if c.level == "hotel")


@lru_cache
def reference() -> dict[str, Any]:
    return _load("reference.json")


@lru_cache
def features_file() -> dict[str, Any]:
    return _load("features.json")


def category_codes() -> tuple[str, ...]:
    return tuple(item["code"] for item in reference()["attraction_categories"])


def amenity_codes() -> tuple[str, ...]:
    return tuple(item["code"] for item in reference()["amenities"])


def visa_regime_labels() -> dict[str, str]:
    return {item["code"]: item["name"] for item in reference()["visa_regimes"]}


def climate_ranges() -> dict[str, tuple[float, float]]:
    return {item["code"]: (item["min_temp_c"], item["max_temp_c"]) for item in reference()["climates"]}


def profile_defaults() -> dict[str, int]:
    return reference()["profile_defaults"]
