"""Фильтрация городов по жёстким ограничениям профиля (01-domain.md §3)."""

from dataclasses import dataclass, field

from app.schemas.profiles import Constraints
from app.services.criteria_values import TripCost, median_price, trip_cost
from app.services.formatting import fmt_money, fmt_number

VISA_REQUIRED_REGIMES = {"evisa", "required"}


@dataclass
class AttractionData:
    id: int
    name: str
    category_code: str
    popularity: int
    text: str
    vector: list[float] | None  # None — вектора нет или он устарел


@dataclass
class CityData:
    """Всё, что нужно для оценки города, в виде простых значений (без ORM)."""

    id: int
    name: str
    country_id: int
    country_name: str
    visa_regime: str
    is_archived: bool
    flight_hours: float
    flight_price_byn: float
    avg_daily_cost_byn: float
    avg_temp_c: float | None = None  # климат выбранного месяца; None — данных нет
    precipitation_mm: float | None = None
    sea_temp_c: float | None = None
    expert_scores: dict[str, float] = field(default_factory=dict)
    hotel_prices: list[float] = field(default_factory=list)  # отели с stars ≥ min_stars
    attractions: list[AttractionData] = field(default_factory=list)

    @property
    def has_climate(self) -> bool:
        return self.avg_temp_c is not None


@dataclass(frozen=True)
class Exclusion:
    code: str
    text: str


def estimate_trip_cost(city: CityData, constraints: Constraints) -> TripCost:
    return trip_cost(
        city.flight_price_byn,
        city.avg_daily_cost_byn,
        median_price(city.hotel_prices),
        constraints.adults,
        constraints.children,
        constraints.nights,
    )


def find_exclusion(city: CityData, constraints: Constraints) -> Exclusion | None:
    """Первая нарушенная причина в порядке таблицы контракта или None, если город допустим."""
    if city.is_archived:
        return Exclusion("archived", "")
    if not city.has_climate:
        return Exclusion("no_climate", "Нет климатических данных за выбранный месяц")
    if constraints.visa_free_only and city.visa_regime in VISA_REQUIRED_REGIMES:
        return Exclusion("visa", "Требуется оформление визы")
    if constraints.max_flight_hours is not None and city.flight_hours > constraints.max_flight_hours:
        return Exclusion("flight", f"Перелёт дольше {fmt_number(constraints.max_flight_hours)} ч")
    if city.country_id in constraints.excluded_country_ids:
        return Exclusion("country_excluded", "Страна исключена вами")
    if not city.hotel_prices:
        return Exclusion("no_hotel", "Нет отелей нужной звёздности")
    if constraints.budget_byn is not None:
        cost = estimate_trip_cost(city, constraints).total
        if cost > constraints.budget_byn:
            return Exclusion(
                "budget",
                f"Оценочная стоимость {fmt_money(cost)} превышает бюджет {fmt_money(constraints.budget_byn)}",
            )
    return None
