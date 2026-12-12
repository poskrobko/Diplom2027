"""Формулы критериев и фильтрация — на конкретных числах (01-domain.md §2–5, §7)."""

import pytest

from app.schemas.profiles import Constraints
from app.services.constraints import CityData, find_exclusion
from app.services.criteria_values import (
    amenities_match,
    attraction_score,
    beach_value,
    category_share,
    climate_comfort,
    median_price,
    rooms_needed,
    round_half_up,
    trip_cost,
)
from app.services.formatting import fmt_money, plural
from app.services.matrix import CriterionSpec, normalized_weights, strengths_weaknesses
from tests.fake_ai import topsis


def test_trip_cost_example() -> None:
    # 2 взрослых + 1 ребёнок, 7 ночей; медиана цен отелей (60, 90, 150) = 90.
    cost = trip_cost(
        flight_price_byn=420,
        avg_daily_cost_byn=45,
        hotel_price=median_price([60, 90, 150]),
        adults=2,
        children=1,
        nights=7,
    )
    assert cost.flight == pytest.approx(1155)  # 420 × (2 + 0,75)
    assert cost.lodging == pytest.approx(1260)  # 90 × 7 × ceil(3/2)=2
    assert cost.daily == pytest.approx(900)  # 45 × (7 + 1) × (2 + 0,5)
    assert cost.total == 3315
    assert cost.rounded() == {"flight": 1155, "lodging": 1260, "daily": 900, "total": 3315}


def test_trip_cost_rounding_half_up_and_rooms() -> None:
    assert rooms_needed(1, 0) == 1 and rooms_needed(2, 0) == 1 and rooms_needed(3, 0) == 2 and rooms_needed(2, 3) == 3
    assert median_price([110, 45]) == 77.5
    # 350 × 2,75 = 962,5; 110 × 7 × 2 = 1540; 55 × 8 × 2,5 = 1100 → 3602,5 → 3603
    assert trip_cost(350, 55, 110, 2, 1, 7).total == 3603


@pytest.mark.parametrize(
    ("temp", "precip", "climate", "expected"),
    [
        (24, 0, None, 10.0),  # warm по умолчанию, внутри 21…27
        (28, 5, "warm", 8.9),  # d = 1 → 9; штраф 5/50 = 0,1
        (30, 100, "warm", 5.0),  # d = 3 → 7; штраф 2
        (19, 250, "mild", 7.0),  # внутри; штраф ограничен 3
        (-1, 25, "cool", 8.5),  # d = 1 → 9; штраф 0,5
        (5, 200, "hot", 0.0),  # d = 22 → 0
        (30, 0, "hot", 10.0),
    ],
)
def test_climate_comfort(temp: float, precip: float, climate: str | None, expected: float) -> None:
    assert climate_comfort(temp, precip, climate) == expected


@pytest.mark.parametrize(
    ("score", "sea", "expected"),
    [(9, 27, 9.0), (9, 22, 9.0), (9, 20, 4.5), (9, 18, 4.5), (9, 17.9, 0.9), (0, None, 0.0), (6, None, 6.0)],
)
def test_beach_sea_coefficient(score: float, sea: float | None, expected: float) -> None:
    assert beach_value(score, sea) == pytest.approx(expected)


def test_category_share_amenities_and_attraction_score() -> None:
    assert category_share(["beach", "family", "history", "food"], ["beach", "history"]) == 5.0
    assert category_share([], ["beach"]) == 0.0
    assert amenities_match(["pool", "wifi"], ["pool", "breakfast", "family_rooms"]) == pytest.approx(0.3333)
    assert amenities_match(["pool"], []) == 0.0
    # 0,6 × 0,5 + 0,25 × 1 + 0,15 × 0,8 = 0,67
    assert attraction_score(0.5, True, 8) == pytest.approx(0.67)
    # без текста интересов: 0,6 × 0 + 0,4 × 0,7 = 0,28
    assert attraction_score(None, False, 7) == pytest.approx(0.28)


def test_formatting() -> None:
    assert fmt_money(1850) == "1 850 \ue000"
    assert fmt_money(2.5) == "3 \ue000"
    assert round_half_up(2.45, 1) == 2.5
    assert [plural(n, "ночь", "ночи", "ночей") for n in (1, 3, 5, 11, 21, 22)] == [
        "ночь",
        "ночи",
        "ночей",
        "ночей",
        "ночь",
        "ночи",
    ]


def _city(**kw) -> CityData:
    base = dict(
        id=1,
        name="Анталья",
        country_id=10,
        country_name="Турция",
        visa_regime="none",
        is_archived=False,
        flight_hours=3.5,
        flight_price_byn=420,
        avg_daily_cost_byn=45,
        avg_temp_c=28,
        precipitation_mm=5,
        sea_temp_c=27,
        hotel_prices=[60, 90, 150],
    )
    base.update(kw)
    return CityData(**base)


def _cons(**kw) -> Constraints:
    return Constraints.model_validate({"month": 7, "nights": 7, "adults": 2, "children": 1, **kw})


def test_exclusions_in_contract_order() -> None:
    assert find_exclusion(_city(), _cons()) is None
    assert find_exclusion(_city(is_archived=True), _cons()).code == "archived"
    assert find_exclusion(_city(avg_temp_c=None), _cons()).text == "Нет климатических данных за выбранный месяц"
    visa = find_exclusion(_city(visa_regime="evisa"), _cons(visa_free_only=True))
    assert (visa.code, visa.text) == ("visa", "Требуется оформление визы")
    assert find_exclusion(_city(visa_regime="on_arrival"), _cons(visa_free_only=True)) is None
    assert find_exclusion(_city(visa_regime="required"), _cons(visa_free_only=False)) is None
    flight = find_exclusion(_city(), _cons(max_flight_hours=3))
    assert (flight.code, flight.text) == ("flight", "Перелёт дольше 3 ч")
    assert find_exclusion(_city(), _cons(max_flight_hours=4.5)) is None
    assert find_exclusion(_city(), _cons(excluded_country_ids=[10])).code == "country_excluded"
    assert find_exclusion(_city(hotel_prices=[]), _cons()).text == "Нет отелей нужной звёздности"
    budget = find_exclusion(_city(), _cons(budget_byn=3000))
    assert budget.code == "budget"
    assert budget.text == "Оценочная стоимость 3 315 \ue000 превышает бюджет 3 000 \ue000"
    assert find_exclusion(_city(), _cons(budget_byn=3315)) is None
    # Порядок: виза проверяется раньше бюджета.
    assert find_exclusion(_city(visa_regime="required"), _cons(visa_free_only=True, budget_byn=300)).code == "visa"


def test_topsis_reference_example() -> None:
    """Проверочный пример контракта 01 §7 (на эталонной реализации фейкового ИИ-сервиса)."""
    result = topsis(
        [
            {"code": "trip_cost", "weight": 5, "direction": "min"},
            {"code": "beach", "weight": 2, "direction": "max"},
            {"code": "culture", "weight": 4, "direction": "max"},
        ],
        [
            {"id": 1, "values": {"trip_cost": 900, "beach": 8, "culture": 9}},
            {"id": 2, "values": {"trip_cost": 600, "beach": 10, "culture": 5}},
            {"id": 3, "values": {"trip_cost": 650, "beach": 1, "culture": 9}},
        ],
    )
    scores = {r["id"]: r["score"] for r in result["ranking"]}
    assert [r["id"] for r in result["ranking"]] == [2, 1, 3]
    assert scores[2] == pytest.approx(0.61, abs=0.01)
    assert scores[1] == pytest.approx(0.57, abs=0.01)
    assert scores[3] == pytest.approx(0.52, abs=0.01)


def test_normalized_weights_and_strengths() -> None:
    specs = [
        CriterionSpec("trip_cost", "Стоимость поездки", "min", 5, 1),
        CriterionSpec("beach", "Пляжный отдых", "max", 2, 3),
        CriterionSpec("culture", "Культура", "max", 0, 4),
    ]
    w = normalized_weights(specs)
    assert w == pytest.approx({"trip_cost": 5 / 7, "beach": 2 / 7})
    sw = strengths_weaknesses(
        {1: {"trip_cost": 0.7, "beach": 0.0}, 2: {"trip_cost": 0.1, "beach": 0.3}},
        {"trip_cost": "Стоимость поездки", "beach": "Пляжный отдых"},
    )
    assert sw[1] == (["Стоимость поездки"], ["Пляжный отдых"])
    assert sw[2] == (["Пляжный отдых"], ["Стоимость поездки"])
