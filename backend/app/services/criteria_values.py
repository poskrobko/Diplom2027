"""Расчёт значений критериев — строго по формулам docs/contracts/01-domain.md §2, §4, §5.

Функции чистые (без БД и сети), поэтому проверяются тестами на конкретных числах.
"""

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.shared_data import climate_ranges

DEFAULT_CLIMATE = "warm"  # при preferred_climate = null


def round_half_up(value: float, digits: int = 0) -> float:
    """Арифметическое округление (встроенный round() округляет 2,5 до 2 — «банковское»)."""
    quantum = Decimal(1).scaleb(-digits)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def round_int(value: float) -> int:
    return int(round_half_up(value))


@dataclass(frozen=True)
class TripCost:
    """Оценка стоимости поездки на всю группу, BYN (без округления)."""

    flight: float
    lodging: float
    daily: float

    @property
    def total(self) -> int:
        return round_int(self.flight + self.lodging + self.daily)

    def rounded(self) -> dict[str, int]:
        return {
            "flight": round_int(self.flight),
            "lodging": round_int(self.lodging),
            "daily": round_int(self.daily),
            "total": self.total,
        }


def rooms_needed(adults: int, children: int) -> int:
    return math.ceil((adults + children) / 2)


def median_price(prices: Sequence[float]) -> float:
    return float(statistics.median(prices))


def trip_cost(
    flight_price_byn: float,
    avg_daily_cost_byn: float,
    hotel_price: float,
    adults: int,
    children: int,
    nights: int,
) -> TripCost:
    """flight = цена × (взрослые + 0,75 × дети); lodging = цена отеля × ночи × номера;
    daily = дневные расходы × (ночи + 1) × (взрослые + 0,5 × дети)."""
    flight = flight_price_byn * (adults + 0.75 * children)
    lodging = hotel_price * nights * rooms_needed(adults, children)
    daily = avg_daily_cost_byn * (nights + 1) * (adults + 0.5 * children)
    return TripCost(flight=flight, lodging=lodging, daily=daily)


def climate_comfort(avg_temp_c: float, precipitation_mm: float, preferred_climate: str | None) -> float:
    """Комфорт климата 0–10: штраф за удаление от целевого диапазона и за осадки."""
    low, high = climate_ranges()[preferred_climate or DEFAULT_CLIMATE]
    # d — расстояние до ближайшей границы целевого диапазона (0 внутри диапазона)
    distance = max(0.0, low - avg_temp_c, avg_temp_c - high)
    temp = max(0.0, 10.0 - distance)
    penalty = min(3.0, precipitation_mm / 50.0)
    return round_half_up(max(0.0, temp - penalty), 1)


def sea_coefficient(sea_temp_c: float | None) -> float:
    if sea_temp_c is None:
        return 1.0  # моря нет — оценка эксперта для таких городов обычно 0
    if sea_temp_c >= 22:
        return 1.0
    if sea_temp_c >= 18:
        return 0.5
    return 0.1


def beach_value(expert_score: float, sea_temp_c: float | None) -> float:
    return round(expert_score * sea_coefficient(sea_temp_c), 4)


def category_share(attraction_categories: Sequence[str], interest_categories: Iterable[str]) -> float:
    """Запасной расчёт interests_match: 10 × доля достопримечательностей нужных категорий."""
    if not attraction_categories:
        return 0.0
    wanted = set(interest_categories)
    hits = sum(1 for code in attraction_categories if code in wanted)
    return round(10.0 * hits / len(attraction_categories), 4)


def amenities_match(hotel_amenities: Iterable[str], desired: Sequence[str]) -> float:
    """Доля желаемых удобств, которые есть в отеле (0–1)."""
    if not desired:
        return 0.0
    present = set(hotel_amenities)
    return round(sum(1 for code in desired if code in present) / len(desired), 4)


def attraction_score(similarity: float | None, category_match: bool, popularity: int) -> float:
    """score = 0,6 × sim + 0,25 × cat + 0,15 × pop; без текста интересов — 0,6 × cat + 0,4 × pop."""
    cat = 1.0 if category_match else 0.0
    pop = popularity / 10.0
    if similarity is None:
        return round(0.6 * cat + 0.4 * pop, 4)
    return round(0.6 * similarity + 0.25 * cat + 0.15 * pop, 4)
