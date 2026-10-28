"""Маршрут по дням: парсер часов работы OSM, гаверсинус, жадная вставка + 2-opt, эндпоинт /v1/route."""

from __future__ import annotations

import random
from datetime import date

import pytest

from app.features.route.geo import haversine_km, travel_minutes
from app.features.route.opening_hours import DAY_MINUTES, parse_opening_hours
from app.features.route.planner import RouteItem, RouteProblem, plan_route, plan_to_dict, two_opt

ALL_DAY = ((0, DAY_MINUTES),)


def h(hh: int, mm: int = 0) -> int:
    return hh * 60 + mm


# ---------- часы работы ----------

# (строка, ожидаемые интервалы по дням Пн..Вс, распознана ли)
OPENING_CASES = [
    ("24/7", [ALL_DAY] * 7, True),
    ("Mo-Su 09:00-18:00", [((h(9), h(18)),)] * 7, True),
    (
        "Mo-Fr 10:00-18:00; Sa 11:00-16:00; Su off",
        [((h(10), h(18)),)] * 5 + [((h(11), h(16)),), ()],
        True,
    ),
    ("Tu-Su 10:00-18:00", [()] + [((h(10), h(18)),)] * 6, True),
    ("Mo-We,Fr-Su 09:30-18:00", [((h(9, 30), h(18)),)] * 3 + [()] + [((h(9, 30), h(18)),)] * 3, True),
    (
        "Tu,We,Su 10:00-18:00; Th-Sa 10:00-21:00",
        [(), ((h(10), h(18)),), ((h(10), h(18)),), ((h(10), h(21)),), ((h(10), h(21)),), ((h(10), h(21)),),
         ((h(10), h(18)),)],
        True,
    ),
    ("Th-Tu 10:30-18:00", [((h(10, 30), h(18)),)] * 2 + [()] + [((h(10, 30), h(18)),)] * 4, True),
    ("Mo-Fr 09:00-13:00,14:00-18:00", [((h(9), h(13)), (h(14), h(18)))] * 5 + [(), ()], True),
    ("Mo-Fr 08:00-12:00, Sa 09:00-12:00", [((h(8), h(12)),)] * 5 + [((h(9), h(12)),), ()], True),
    ("10:00-18:00", [((h(10), h(18)),)] * 7, True),
    ("Mo-Su 18:00-02:00", [((h(18), DAY_MINUTES),)] * 7, True),
    ("Mo-Fr 09:00-18:00; PH off", [((h(9), h(18)),)] * 5 + [(), ()], True),
    ("Mo-Fr 09:00-18:00; We off", [((h(9), h(18)),)] * 2 + [()] + [((h(9), h(18)),)] * 2 + [(), ()], True),
    ("Mo-Su 00:00-24:00", [ALL_DAY] * 7, True),
    ("mo-fr 10:00-17:00", [((h(10), h(17)),)] * 5 + [(), ()], True),
    ("Sa-Su", [()] * 5 + [ALL_DAY, ALL_DAY], True),
    ("Mo–Fr 10:00–18:00", [((h(10), h(18)),)] * 5 + [(), ()], True),  # длинные тире
    ("по предварительной записи", [ALL_DAY] * 7, False),
    ("sunrise-sunset", [ALL_DAY] * 7, False),
    ("Mo-Fr 25:00-26:00", [ALL_DAY] * 7, False),
    ("Jan-Mar Mo-Fr 10:00-16:00", [ALL_DAY] * 7, False),
    ("", [ALL_DAY] * 7, False),
    (None, [ALL_DAY] * 7, False),
]


@pytest.mark.parametrize(("text", "week", "recognized"), OPENING_CASES)
def test_opening_hours_parser(text, week, recognized) -> None:
    oh = parse_opening_hours(text)
    assert [oh.intervals(d) for d in range(7)] == [tuple(x) for x in week]
    assert oh.recognized is recognized


def test_opening_hours_fits_duration() -> None:
    oh = parse_opening_hours("Mo-Fr 09:00-13:00,14:00-18:00")
    assert oh.is_open_for(0, 240) and not oh.is_open_for(0, 241) and not oh.is_open_for(6, 30)


# ---------- расстояния ----------


def test_haversine_known_distance() -> None:
    # Минск (53.9006, 27.5590) — Москва (55.7558, 37.6176): ≈ 675 км по дуге большого круга.
    assert haversine_km(53.9006, 27.5590, 55.7558, 37.6176) == pytest.approx(675, abs=5)
    # Один градус широты ≈ 111,2 км.
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.19, abs=0.05)
    assert haversine_km(41.38, 2.17, 41.38, 2.17) == 0.0


def test_travel_minutes_with_street_factor() -> None:
    km = haversine_km(41.38, 2.17, 41.39, 2.18)
    expected = km * 1.3 / 12 * 60
    assert travel_minutes(41.38, 2.17, 41.39, 2.18, 12) == int(expected) + 1  # округление вверх
    assert travel_minutes(41.38, 2.17, 41.38, 2.17, 12) == 0


# ---------- планировщик ----------

START = (41.3870, 2.1700)
MONDAY = date(2027, 7, 5)


def _item(i, dlat=0.0, dlon=0.0, dur=60, score=0.5, hours=None) -> RouteItem:
    return RouteItem(i, START[0] + dlat, START[1] + dlon, dur, score, hours)


def _check_plan_valid(plan, items, max_per_day, day_start, day_minutes) -> None:
    by_id = {it.id: it for it in items}
    for d in plan.days:
        assert len(d.visits) <= max_per_day
        t = day_start
        for v in d.visits:
            oh = parse_opening_hours(by_id[v.id].opening_hours)
            assert v.arrival == t + v.travel and v.start >= v.arrival
            assert v.depart - v.start == by_id[v.id].duration
            assert any(a <= v.start and v.depart <= b for a, b in oh.intervals(d.weekday)), (v, d.weekday)
            t = v.depart
        assert t <= day_start + day_minutes


def test_respects_windows_and_day_limit() -> None:
    rnd = random.Random(5)
    hours = [None, "Tu-Su 10:00-18:00", "Mo-Fr 09:00-17:00", "Mo-Su 14:00-20:00", "Mo-Su 09:00-12:00"]
    items = [
        _item(i, rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03), rnd.choice([45, 60, 90, 120]), rnd.random(),
              rnd.choice(hours))
        for i in range(1, 31)
    ]
    plan = plan_route(START, items, days=3, day_start=h(9, 30), day_minutes=480, date_from=MONDAY, max_per_day=4)
    _check_plan_valid(plan, items, 4, h(9, 30), 480)
    scheduled = {v.id for d in plan.days for v in d.visits}
    unscheduled = {i for i, _ in plan.unscheduled}
    assert scheduled | unscheduled == {it.id for it in items} and not scheduled & unscheduled
    assert all(r == "no_time" for _, r in plan.unscheduled)  # все объекты открыты хотя бы в один день


def test_closed_object_moved_to_open_day() -> None:
    # Понедельник — выходной у музея: он должен попасть на вторник, а не в понедельник.
    items = [_item(1, 0.01, 0.0, 90, 1.0, "Tu-Su 10:00-18:00"), _item(2, 0.0, 0.01, 60, 0.5)]
    plan = plan_route(START, items, days=2, day_start=h(9, 30), day_minutes=480, date_from=MONDAY)
    day_of = {v.id: d.weekday for d in plan.days for v in d.visits}
    assert day_of[1] == 1  # вторник
    museum = next(v for d in plan.days for v in d.visits if v.id == 1)
    assert museum.start >= h(10)  # ожидание открытия


def test_closed_on_all_days_unscheduled() -> None:
    items = [_item(1, 0.01, 0, 60, 1.0, "Sa-Su 10:00-18:00"), _item(2, 0, 0.01, 60, 0.5, "Mo-Su 06:00-08:00")]
    plan = plan_route(START, items, days=3, day_start=h(9, 30), day_minutes=480, date_from=MONDAY)
    assert plan.unscheduled == [(1, "closed"), (2, "closed")]
    assert all(not d.visits for d in plan.days)


def test_reasons_no_coordinates_and_no_time() -> None:
    items = [
        RouteItem(1, None, None, 60, 1.0),
        _item(2, 0.0, 0.01, 600, 1.0),  # дольше дня
        _item(3, 0.0, 0.01, 200, 0.9),
        _item(4, 0.01, 0.0, 200, 0.8),
        _item(5, 0.01, 0.01, 200, 0.1),  # третий длинный объект не помещается в один день
    ]
    plan = plan_route(START, items, days=1, day_start=h(9), day_minutes=480, date_from=MONDAY)
    assert dict(plan.unscheduled) == {1: "no_coordinates", 2: "no_time", 5: "no_time"}
    assert [v.id for v in plan.days[0].visits] in ([3, 4], [4, 3])


def test_max_per_day_and_spread_over_days() -> None:
    items = [_item(i, 0.001 * i, 0.0, 30, 1.0) for i in range(1, 9)]
    plan = plan_route(START, items, days=2, day_start=h(9), day_minutes=600, date_from=MONDAY, max_per_day=3)
    assert [len(d.visits) for d in plan.days] == [3, 3]
    assert len(plan.unscheduled) == 2


def test_higher_utility_preferred_when_time_is_short() -> None:
    items = [_item(1, 0.005, 0, 120, 0.2), _item(2, 0.005, 0.001, 120, 0.9), _item(3, 0.004, 0, 120, 0.5)]
    plan = plan_route(START, items, days=1, day_start=h(9), day_minutes=250, date_from=MONDAY)
    assert {v.id for v in plan.days[0].visits} == {2, 3}
    assert plan.total_score == pytest.approx(1.4)


def test_two_opt_never_worse() -> None:
    rnd = random.Random(42)
    for trial in range(30):
        items = [_item(i, rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), 30) for i in range(8)]
        p = RouteProblem(START, items, day_start=h(8), day_minutes=900, speed_kmh=12)
        seq = list(range(8))
        rnd.shuffle(seq)
        assert p.simulate(seq, 0) is not None, trial
        better = two_opt(p, seq, 0)
        assert sorted(better) == sorted(seq)
        assert p.path_travel(better) <= p.path_travel(seq)
        assert p.simulate(better, 0) is not None


def test_two_opt_fixes_crossing() -> None:
    # Точки на прямой к востоку от старта: обход 1 → 3 → 2 → 4 хуже, чем 1 → 2 → 3 → 4.
    items = [_item(i, 0.0, 0.01 * (i + 1), 10) for i in range(4)]
    p = RouteProblem(START, items, day_start=h(9), day_minutes=600, speed_kmh=12)
    better = two_opt(p, [0, 2, 1, 3], 0)
    assert better == [0, 1, 2, 3]
    assert p.path_travel(better) < p.path_travel([0, 2, 1, 3])


def test_two_opt_keeps_windows() -> None:
    # Разворот сократил бы путь, но нарушил бы окно: объект 1 работает только до 10:00.
    items = [_item(0, 0.0, 0.03, 30), _item(1, 0.0, 0.01, 30, hours="Mo-Su 09:00-10:00")]
    p = RouteProblem(START, items, day_start=h(9), day_minutes=600, speed_kmh=12)
    assert p.simulate([1, 0], 0) is not None and p.simulate([0, 1], 0) is None
    assert two_opt(p, [1, 0], 0) == [1, 0]


def test_deterministic() -> None:
    rnd = random.Random(9)
    items = [_item(i, rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03), 60, round(rnd.random(), 2),
                   rnd.choice([None, "Tu-Su 10:00-18:00"])) for i in range(20)]
    first = plan_to_dict(plan_route(START, items, 7, h(9, 30), 480, MONDAY))
    for _ in range(3):
        assert plan_to_dict(plan_route(START, items, 7, h(9, 30), 480, MONDAY)) == first
    # Порядок объектов во входе не влияет на результат.
    shuffled = list(items)
    random.Random(1).shuffle(shuffled)
    assert plan_to_dict(plan_route(START, shuffled, 7, h(9, 30), 480, MONDAY))["days"] == first["days"]


def test_equal_ratio_tie_by_id() -> None:
    items = [_item(2, 0.0, 0.01, 60, 0.5), _item(1, 0.0, -0.01, 60, 0.5)]  # симметричны относительно старта
    plan = plan_route(START, items, days=1, day_start=h(9), day_minutes=90, date_from=MONDAY)
    assert [v.id for v in plan.days[0].visits] == [1]


def test_invalid_parameters() -> None:
    with pytest.raises(ValueError):
        plan_route(START, [], days=0, day_start=h(9), day_minutes=480, date_from=MONDAY)
    with pytest.raises(ValueError):
        plan_route(START, [], days=1, day_start=h(20), day_minutes=480, date_from=MONDAY)
    with pytest.raises(ValueError):
        plan_route(START, [_item(1), _item(1)], days=1, day_start=h(9), day_minutes=480, date_from=MONDAY)


# ---------- эндпоинт ----------


def test_route_endpoint(diploma_client, auth) -> None:
    req = {
        "start": {"lat": 41.38, "lon": 2.17},
        "days": 2,
        "day_start": "09:30",
        "day_minutes": 480,
        "date_from": "2027-07-01",
        "speed_kmh": 12,
        "items": [
            {"id": 101, "lat": 41.4036, "lon": 2.1744, "duration_min": 90, "score": 0.82,
             "opening_hours": "Tu-Su 10:00-18:00"},
            {"id": 102, "lat": 41.3851, "lon": 2.1734, "duration_min": 60, "score": 0.5},
            {"id": 130, "duration_min": 60, "score": 0.9},
        ],
        "max_per_day": 5,
    }
    body = diploma_client.post("/v1/route", json=req, headers=auth).json()
    assert body["algorithm"] == "greedy+2opt"
    assert [d["weekday"] for d in body["days"]] == ["Чт", "Пт"]
    assert body["days"][0]["date"] == "2027-07-01"
    assert body["unscheduled"] == [{"id": 130, "reason": "no_coordinates"}]
    assert body["total_score"] == pytest.approx(1.32)
    for d in body["days"]:
        assert d["free_min"] == 480 - d["travel_min"] - d["visit_min"]
        for it in d["items"]:
            assert set(it) >= {"id", "arrive", "depart", "travel_min"}
    museum = next(it for d in body["days"] for it in d["items"] if it["id"] == 101)
    assert museum["arrive"] >= "10:00"


def test_route_endpoint_validation(diploma_client, auth) -> None:
    base = {"start": {"lat": 41.38, "lon": 2.17}, "days": 1, "items": []}
    assert diploma_client.post("/v1/route", json=base, headers=auth).status_code == 200
    r = diploma_client.post("/v1/route", json=base | {"day_start": "25:00"}, headers=auth)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    r = diploma_client.post("/v1/route", json=base | {"day_start": "20:00", "day_minutes": 480}, headers=auth)
    assert r.status_code == 422
