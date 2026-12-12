"""Демо-матрица «города × критерии» по данным seed/ (упрощённый расчёт значений по 01-domain.md §2).

Используется только оценкой (`python -m app.eval methods|route`): сервис в работе данные не читает.
Упрощения: жёсткие ограничения профиля (бюджет, виза, перелёт) не применяются — сравниваются
все 33 города; `interests_match` — без эмбеддингов, по доле достопримечательностей нужных категорий.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.config import REPO_ROOT

SEED_DIR = REPO_ROOT / "seed"
CLIMATE_RANGES = {"hot": (27, 35), "warm": (21, 27), "mild": (14, 21), "cool": (0, 14)}


@dataclass(frozen=True)
class Scenario:
    code: str
    title: str
    month: int
    weights: dict[str, float]
    adults: int = 2
    children: int = 0
    nights: int = 7
    preferred_climate: str = "warm"
    interest_categories: tuple[str, ...] = field(default_factory=tuple)


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "beach_july", "Пляжный отдых вдвоём в июле", 7,
        {"trip_cost": 4, "climate_comfort": 4, "beach": 5, "culture": 1, "nature": 2, "gastronomy": 2,
         "nightlife": 2, "safety": 3, "family_friendly": 0, "interests_match": 3, "flight_time": 2},
        interest_categories=("beach",),
    ),
    Scenario(
        "culture_may", "Культурная поездка в мае", 5,
        {"trip_cost": 3, "climate_comfort": 3, "beach": 0, "culture": 5, "nature": 2, "gastronomy": 4,
         "nightlife": 1, "safety": 3, "family_friendly": 0, "interests_match": 4, "flight_time": 2},
        preferred_climate="mild", interest_categories=("history", "museum"),
    ),
    Scenario(
        "family_august", "Семейный недорогой отдых в августе (2 взрослых + ребёнок)", 8,
        {"trip_cost": 5, "climate_comfort": 3, "beach": 4, "culture": 2, "nature": 2, "gastronomy": 1,
         "nightlife": 0, "safety": 4, "family_friendly": 5, "interests_match": 3, "flight_time": 3},
        children=1, interest_categories=("family", "beach", "entertainment"),
    ),
    Scenario(
        "equal_october", "Равные веса, октябрь", 10,
        {c: 3 for c in ("trip_cost", "climate_comfort", "beach", "culture", "nature", "gastronomy", "nightlife",
                        "safety", "family_friendly", "flight_time")},
    ),
)

DIRECTIONS = {"trip_cost": "min", "flight_time": "min"}


@lru_cache
def load_seed(seed_dir: Path = SEED_DIR) -> dict[str, list[dict]]:
    return {
        name: json.loads((seed_dir / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("cities", "climate", "hotels", "attractions")
    }


def climate_comfort(t: float, precipitation: float, preferred: str) -> float:
    lo, hi = CLIMATE_RANGES[preferred]
    d = 0.0 if lo <= t <= hi else min(abs(t - lo), abs(t - hi))
    temp = max(0.0, 10 - d)
    return round(max(0.0, temp - min(3.0, precipitation / 50)), 1)


def beach_value(expert: float, sea_temp: float | None) -> float:
    if sea_temp is None or sea_temp >= 22:  # нет моря (оценка эксперта ≈ 0) или тёплое море
        k = 1.0
    elif sea_temp >= 18:
        k = 0.5
    else:
        k = 0.1
    return round(expert * k, 2)


def build_matrix(sc: Scenario, seed: dict[str, list[dict]] | None = None) -> tuple[list[dict], list[dict]]:
    """→ (criteria для /v1/rank, alternatives с id = ключ города и name)."""
    seed = seed or load_seed()
    climate = {(c["city_key"], c["month"]): c for c in seed["climate"]}
    hotels: dict[str, list[float]] = {}
    for h in seed["hotels"]:
        hotels.setdefault(h["city_key"], []).append(float(h["price_per_night_byn"]))
    attractions: dict[str, list[str]] = {}
    for a in seed["attractions"]:
        attractions.setdefault(a["city_key"], []).append(a["category"])

    travelers = sc.adults + sc.children
    rooms = math.ceil(travelers / 2)
    alternatives = []
    for city in seed["cities"]:
        key = city["key"]
        cl = climate[(key, sc.month)]
        flight = city["flight_price_byn"] * (sc.adults + 0.75 * sc.children)
        lodging = statistics.median(hotels[key]) * sc.nights * rooms
        daily = city["avg_daily_cost_byn"] * (sc.nights + 1) * (sc.adults + 0.5 * sc.children)
        cats = attractions.get(key, [])
        values = {
            "trip_cost": round(flight + lodging + daily),
            "climate_comfort": climate_comfort(cl["avg_temp_c"], cl["precipitation_mm"], sc.preferred_climate),
            "beach": beach_value(city["scores"]["beach"], cl.get("sea_temp_c")),
            **{c: float(city["scores"][c]) for c in ("culture", "nature", "gastronomy", "nightlife", "safety",
                                                      "family_friendly")},
            "flight_time": float(city["flight_hours"]),
        }
        if sc.interest_categories and cats:
            values["interests_match"] = round(10 * sum(c in sc.interest_categories for c in cats) / len(cats), 2)
        alternatives.append({"id": key, "name": city["name"], "values": values})
    weights = dict(sc.weights)
    if not sc.interest_categories:
        weights["interests_match"] = 0  # при пустых категориях критерий исключается
    criteria = [
        {"code": code, "weight": w, "direction": DIRECTIONS.get(code, "max")} for code, w in weights.items()
    ]
    return criteria, alternatives
