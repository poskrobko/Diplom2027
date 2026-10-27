"""Справочники предметной области из shared/*.json (критерии, категории, удобства)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class CodeName:
    code: str
    name: str
    description: str = ""


@dataclass(frozen=True)
class Reference:
    city_criteria: tuple[CodeName, ...]
    hotel_criteria: tuple[CodeName, ...]
    categories: tuple[CodeName, ...]
    amenities: tuple[CodeName, ...]
    climates: tuple[str, ...] = ("hot", "warm", "mild", "cool")
    defaults: dict = field(default_factory=dict)

    @property
    def city_codes(self) -> list[str]:
        return [c.code for c in self.city_criteria]

    @property
    def hotel_codes(self) -> list[str]:
        return [c.code for c in self.hotel_criteria]

    @property
    def category_codes(self) -> list[str]:
        return [c.code for c in self.categories]

    @property
    def amenity_codes(self) -> list[str]:
        return [c.code for c in self.amenities]


@lru_cache
def load_reference(shared_dir: Path) -> Reference:
    criteria = json.loads((shared_dir / "criteria.json").read_text(encoding="utf-8"))
    ref = json.loads((shared_dir / "reference.json").read_text(encoding="utf-8"))
    city = tuple(
        CodeName(c["code"], c["name"], c.get("description", "")) for c in criteria if c["level"] == "city"
    )
    hotel = tuple(
        CodeName(c["code"], c["name"], c.get("description", "")) for c in criteria if c["level"] == "hotel"
    )
    return Reference(
        city_criteria=city,
        hotel_criteria=hotel,
        categories=tuple(CodeName(c["code"], c["name"]) for c in ref["attraction_categories"]),
        amenities=tuple(CodeName(c["code"], c["name"]) for c in ref["amenities"]),
        climates=tuple(c["code"] for c in ref["climates"]),
        defaults=dict(ref.get("profile_defaults", {})),
    )
