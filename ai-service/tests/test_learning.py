"""Корректировка весов по оценке подборки: Δ_j = η·((rating − 3)/2)·(u_j − ū) ± 1 за отметки, η = 2.

Ручной пример: веса beach 4, culture 3, trip_cost 5, safety 2, nightlife 0;
полезности u: beach 1,0; culture 0,2; trip_cost 0,6; safety 0,5; nightlife 0,9.
nightlife (вес 0, не отмечен) не участвует; ū = (1,0 + 0,2 + 0,6 + 0,5)/4 = 0,575.
Оценка 5 → множитель η·(5 − 3)/2 = 2:
  beach:     4 + 2·0,425  = 4,85 → 5   (сильный критерий города — вес растёт)
  culture:   3 − 2·0,375  = 2,25 → 2   (слабый — вес снижается)
  trip_cost: 5 + 2·0,025  = 5,05 → 5   (без изменений)
  safety:    2 − 2·0,075  = 1,85 → 2   (без изменений)
Оценка 1 → множитель −2: beach 3,15 → 3; culture 3,75 → 4.
"""

from __future__ import annotations

import pytest

from app.features.learning.learn import learn_weights, round_half_up

WEIGHTS = {"beach": 4, "culture": 3, "trip_cost": 5, "safety": 2, "nightlife": 0}
UTIL = {"beach": 1.0, "culture": 0.2, "trip_cost": 0.6, "safety": 0.5, "nightlife": 0.9}


def test_high_rating_directions() -> None:
    after, changes = learn_weights(WEIGHTS, UTIL, rating=5)
    assert after == {"beach": 5, "culture": 2, "trip_cost": 5, "safety": 2, "nightlife": 0}
    by_code = {c.code: c for c in changes}
    assert set(by_code) == {"beach", "culture"}
    assert by_code["beach"].delta == pytest.approx(0.85)
    assert by_code["culture"].delta == pytest.approx(-0.75)
    assert by_code["beach"].reason == "Высокая оценка подборки, сильный критерий города"
    assert by_code["culture"].reason == "Высокая оценка подборки, слабый критерий города"


def test_low_rating_reverses_directions() -> None:
    after, changes = learn_weights(WEIGHTS, UTIL, rating=1)
    assert after["beach"] == 3 and after["culture"] == 4
    assert {c.code: c.reason for c in changes}["beach"] == "Низкая оценка подборки, сильный критерий города"


def test_neutral_rating_only_marks() -> None:
    after, changes = learn_weights(WEIGHTS, UTIL, rating=3, liked=["nightlife"], disliked=["trip_cost"])
    assert after == {"beach": 4, "culture": 3, "trip_cost": 4, "safety": 2, "nightlife": 1}
    reasons = {c.code: c.reason for c in changes}
    assert reasons == {"trip_cost": "Вы отметили «не понравилось»", "nightlife": "Вы отметили «понравилось»"}


def test_zero_weight_untouched_without_mark() -> None:
    after, _ = learn_weights({"nightlife": 0, "beach": 3}, {"nightlife": 1.0, "beach": 0.0}, rating=5)
    assert after["nightlife"] == 0
    # Неучаствующий критерий не влияет и на среднее: ū = 0 → beach не меняется.
    assert after["beach"] == 3


def test_clip_0_5() -> None:
    after, changes = learn_weights({"a": 1, "b": 5}, {"a": 1.0, "b": 0.0}, rating=1, disliked=["a"])
    # a: 1 − 2·0,5 − 1 = −1 → 0; b: 5 + 2·0,5 = 6 → 5.
    assert after == {"a": 0, "b": 5}
    assert [c.code for c in changes] == ["a"]
    after, changes = learn_weights({"a": 5, "b": 0}, {}, rating=5, liked=["a"], disliked=["b"])
    assert after == {"a": 5, "b": 0} and changes == []


def test_marks_combined_with_rating() -> None:
    after, changes = learn_weights({"a": 2, "b": 2}, {"a": 0.75, "b": 0.25}, rating=5, liked=["b"])
    # ū = 0,5; a: 2 + 0,5 = 2,5 → 3 (округление половины вверх); b: 2 − 0,5 + 1 = 2,5 → 3.
    assert after == {"a": 3, "b": 3}
    assert {c.code: c.reason for c in changes}["b"] == (
        "Вы отметили «понравилось»; высокая оценка подборки, слабый критерий города"
    )


def test_unknown_marks_ignored() -> None:
    after, changes = learn_weights({"beach": 3}, {"beach": 0.5}, rating=3, liked=["price_per_night"])
    assert after == {"beach": 3} and changes == []


def test_round_half_up() -> None:
    assert [round_half_up(x) for x in (0.5, 1.5, 2.5, 2.49, -0.5, -1.5)] == [1, 2, 3, 2, -1, -2]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"rating": 0}, "от 1 до 5"),
        ({"rating": 4, "liked": ["beach"], "disliked": ["beach"]}, "одновременно"),
    ],
)
def test_validation(kwargs, message) -> None:
    with pytest.raises(ValueError, match=message):
        learn_weights(WEIGHTS, UTIL, **kwargs)
    with pytest.raises(ValueError, match="0–1"):
        learn_weights(WEIGHTS, {"beach": 1.5}, rating=4)


def test_learn_endpoint(diploma_client, auth) -> None:
    req = {"weights": WEIGHTS, "utilities": UTIL, "rating": 5, "liked": [], "disliked": []}
    body = diploma_client.post("/v1/profile/learn", json=req, headers=auth).json()
    assert body["weights_before"] == WEIGHTS
    assert body["weights_after"]["beach"] == 5 and body["weights_after"]["culture"] == 2
    beach = next(c for c in body["changes"] if c["code"] == "beach")
    assert beach == {
        "code": "beach", "name": "Пляжный отдых", "from": 4, "to": 5, "delta": 0.85,
        "reason": "Высокая оценка подборки, сильный критерий города",
    }
    r = diploma_client.post("/v1/profile/learn", json=req | {"weights": {"beach": 7}}, headers=auth)
    assert r.status_code == 422
    r = diploma_client.post("/v1/profile/learn", json=req | {"rating": 6}, headers=auth)
    assert r.status_code == 422
