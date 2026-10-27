"""TOPSIS: проверочный пример 01-domain.md §7 и граничные случаи."""

from __future__ import annotations

import numpy as np
import pytest

from app.methods.base import build_problem
from app.methods.topsis import normalize_weights, rank_topsis, topsis

# Проверочный пример: стоимость (min), пляж (max), культура (max); веса 5, 2, 4.
EXAMPLE_MATRIX = [[900, 8, 9], [600, 10, 5], [650, 1, 9]]  # Барселона, Анталья, Прага
EXAMPLE_WEIGHTS = [5, 2, 4]
EXAMPLE_DIRS = ["min", "max", "max"]
EXAMPLE_IDS = [1, 2, 3]

EXAMPLE_REQUEST = {
    "method": "topsis",
    "criteria": [
        {"code": "trip_cost", "weight": 5, "direction": "min"},
        {"code": "beach", "weight": 2, "direction": "max"},
        {"code": "culture", "weight": 4, "direction": "max"},
    ],
    "alternatives": [
        {"id": 1, "values": {"trip_cost": 900, "beach": 8, "culture": 9}},
        {"id": 2, "values": {"trip_cost": 600, "beach": 10, "culture": 5}},
        {"id": 3, "values": {"trip_cost": 650, "beach": 1, "culture": 9}},
    ],
}


def test_reference_example_closeness_and_order() -> None:
    res = topsis(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    c = dict(zip(EXAMPLE_IDS, res.closeness, strict=True))
    assert c[2] == pytest.approx(0.61, abs=0.01)  # Анталья
    assert c[1] == pytest.approx(0.57, abs=0.01)  # Барселона
    assert c[3] == pytest.approx(0.52, abs=0.01)  # Прага
    assert [EXAMPLE_IDS[i] for i in res.order] == [2, 1, 3]


def test_intermediate_values() -> None:
    res = topsis(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS)
    assert res.weights.sum() == pytest.approx(1.0)
    assert res.weights == pytest.approx([5 / 11, 2 / 11, 4 / 11])
    # Векторная нормализация: столбцы единичной длины.
    assert np.linalg.norm(res.normalized, axis=0) == pytest.approx([1, 1, 1])
    assert res.weighted == pytest.approx(res.normalized * res.weights)
    # Идеал: минимум по стоимости, максимум по пляжу и культуре.
    assert res.ideal[0] == pytest.approx(res.weighted[:, 0].min())
    assert res.ideal[1] == pytest.approx(res.weighted[:, 1].max())
    assert res.anti_ideal[0] == pytest.approx(res.weighted[:, 0].max())
    assert res.anti_ideal[2] == pytest.approx(res.weighted[:, 2].min())
    d_plus = np.sqrt(((res.weighted - res.ideal) ** 2).sum(axis=1))
    assert res.d_plus == pytest.approx(d_plus)
    assert res.closeness == pytest.approx(res.d_minus / (res.d_plus + res.d_minus))


def test_contributions_formula() -> None:
    res = topsis(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS)
    r, w = res.normalized, res.weights
    span = r.max(axis=0) - r.min(axis=0)
    u = np.empty_like(r)
    u[:, 0] = (r[:, 0].max() - r[:, 0]) / span[0]  # min-критерий «стоимость»
    u[:, 1:] = (r[:, 1:] - r[:, 1:].min(axis=0)) / span[1:]  # max-критерии
    assert res.utility == pytest.approx(u)
    s = w * u
    expected = res.closeness[:, None] * s / s.sum(axis=1, keepdims=True)
    assert res.contributions == pytest.approx(expected)
    # Анталья — самая дешёвая: полная полезность по стоимости; Барселона — самая дорогая: вклад 0.
    assert res.utility[1, 0] == pytest.approx(1.0) and res.contributions[0, 0] == pytest.approx(0.0)
    assert np.all(res.contributions >= 0)


def test_contributions_sum_equals_score_reference_example() -> None:
    res = topsis(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    sums = res.contributions.sum(axis=1)
    assert sums == pytest.approx(res.closeness, abs=1e-12)
    totals = dict(zip(EXAMPLE_IDS, sums, strict=True))
    assert totals[2] == pytest.approx(0.61, abs=0.01)  # Анталья
    assert totals[1] == pytest.approx(0.57, abs=0.01)  # Барселона
    assert totals[3] == pytest.approx(0.52, abs=0.01)  # Прага
    # Порядок по сумме вкладов совпадает с рангом TOPSIS.
    assert sorted(EXAMPLE_IDS, key=lambda i: -totals[i]) == [EXAMPLE_IDS[i] for i in res.order]


@pytest.mark.parametrize("seed", range(20))
def test_contributions_sum_equals_score_random(seed: int) -> None:
    rng = np.random.default_rng(seed)
    m, n = int(rng.integers(1, 8)), int(rng.integers(1, 6))
    x = rng.uniform(0, 100, size=(m, n))
    if n > 1:
        x[:, 0] = x[0, 0]  # столбец с равными значениями (u = 1)
    res = topsis(x, rng.integers(1, 6, size=n), rng.choice(["min", "max"], size=n).tolist())
    assert res.contributions.sum(axis=1) == pytest.approx(res.closeness, abs=1e-12)


def test_contributions_zero_utility_falls_back_to_weights() -> None:
    # Худшая по всем критериям альтернатива: Σ s = 0 → вклад C_i × w_j (здесь C_i = 0).
    res = topsis([[1, 1], [2, 2]], [1, 3], ["max", "max"])
    assert res.utility[0] == pytest.approx([0, 0])
    assert res.contributions[0] == pytest.approx(res.closeness[0] * res.weights)


def test_zero_column() -> None:
    res = topsis([[1, 0], [2, 0], [3, 0]], [1, 1], ["max", "max"])
    assert np.all(res.normalized[:, 1] == 0)
    assert np.all(np.isfinite(res.closeness))
    assert np.all(res.utility[:, 1] == 1)  # равные границы → u = 1
    assert res.contributions.sum(axis=1) == pytest.approx(res.closeness)
    assert list(res.order) == [2, 1, 0]


def test_single_alternative_scores_one() -> None:
    res = topsis([[500, 7]], [3, 2], ["min", "max"])
    assert res.closeness[0] == 1.0
    assert res.contributions[0] == pytest.approx(res.weights)  # u = 1 → вклад = C × w = w
    assert res.contributions[0].sum() == pytest.approx(1.0)


def test_identical_alternatives_tie_by_id() -> None:
    res = topsis([[5, 5], [5, 5], [5, 5]], [1, 1], ["max", "min"], ids=[30, 10, 20])
    assert np.all(res.closeness == 0)
    assert [[30, 10, 20][i] for i in res.order] == [10, 20, 30]


def test_direction_matters() -> None:
    m = [[100], [200]]
    assert list(topsis(m, [1], ["min"]).order) == [0, 1]
    assert list(topsis(m, [1], ["max"]).order) == [1, 0]


def test_zero_weight_excludes_criterion() -> None:
    # Критерий с весом 0 не влияет на результат и не требует значений.
    with_zero = build_problem(
        [("a", 3, "max"), ("b", 0, "max")],
        [(1, {"a": 1}), (2, {"a": 5})],
    )
    assert with_zero.codes == ["a"]
    out = rank_topsis(with_zero)
    assert set(out["weights"]) == {"a"}
    assert out["weights"]["a"] == 1.0
    assert [r["id"] for r in out["ranking"]] == [2, 1]


def test_weights_validation() -> None:
    with pytest.raises(ValueError):
        normalize_weights([0, 0])
    with pytest.raises(ValueError):
        normalize_weights([1, -1])
    with pytest.raises(ValueError):
        build_problem([("a", 0, "max")], [(1, {"a": 1})])
    with pytest.raises(ValueError, match="нет значений"):
        build_problem([("a", 1, "max"), ("b", 1, "min")], [(1, {"a": 1})])


def test_rank_endpoint_reference_example(client, auth) -> None:
    r = client.post("/v1/rank", json=EXAMPLE_REQUEST, headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "topsis"
    assert [x["id"] for x in body["ranking"]] == [2, 1, 3]
    assert [x["rank"] for x in body["ranking"]] == [1, 2, 3]
    scores = {x["id"]: x["score"] for x in body["ranking"]}
    assert scores[2] == pytest.approx(0.61, abs=0.01)
    assert scores[1] == pytest.approx(0.57, abs=0.01)
    assert scores[3] == pytest.approx(0.52, abs=0.01)
    assert body["weights"] == {"trip_cost": 0.4545, "beach": 0.1818, "culture": 0.3636}
    top = body["ranking"][0]
    assert set(top) == {"id", "rank", "score", "normalized", "weighted", "contributions", "d_plus", "d_minus"}
    assert set(body["ideal"]) == set(body["anti_ideal"]) == {"trip_cost", "beach", "culture"}
    # Сумма вкладов каждой альтернативы равна её score (и после округления до 4 знаков).
    for alt in body["ranking"]:
        assert round(sum(alt["contributions"].values()), 4) == alt["score"]


def test_rank_endpoint_contract_sample(client, auth) -> None:
    req = {
        "method": "topsis",
        "criteria": [
            {"code": "trip_cost", "weight": 5, "direction": "min"},
            {"code": "beach", "weight": 2, "direction": "max"},
        ],
        "alternatives": [
            {"id": 5, "values": {"trip_cost": 600, "beach": 10}},
            {"id": 7, "values": {"trip_cost": 900, "beach": 8}},
        ],
    }
    body = client.post("/v1/rank", json=req, headers=auth).json()
    assert body["weights"] == {"trip_cost": 0.7143, "beach": 0.2857}
    first = body["ranking"][0]
    assert first["id"] == 5 and first["score"] == 1.0
    assert first["normalized"] == {"trip_cost": 0.5547, "beach": 0.7809}
    assert first["contributions"] == {"trip_cost": 0.7143, "beach": 0.2857}
    assert body["ideal"] == {"trip_cost": 0.3962, "beach": 0.2231}


def test_rank_endpoint_single_alternative(client, auth) -> None:
    req = {
        "method": "topsis",
        "criteria": [{"code": "trip_cost", "weight": 1, "direction": "min"}],
        "alternatives": [{"id": "a", "values": {"trip_cost": 1000}}],
    }
    body = client.post("/v1/rank", json=req, headers=auth).json()
    assert body["ranking"][0]["score"] == 1.0


def test_rank_endpoint_missing_value_422(client, auth) -> None:
    req = {
        "method": "topsis",
        "criteria": [
            {"code": "trip_cost", "weight": 1, "direction": "min"},
            {"code": "beach", "weight": 1, "direction": "max"},
        ],
        "alternatives": [{"id": 1, "values": {"trip_cost": 1}}, {"id": 2, "values": {"trip_cost": 2, "beach": 1}}],
    }
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert "beach" in r.json()["detail"]


def test_rank_endpoint_zero_weight_no_values_needed(client, auth) -> None:
    req = {
        "method": "topsis",
        "criteria": [
            {"code": "trip_cost", "weight": 1, "direction": "min"},
            {"code": "beach", "weight": 0, "direction": "max"},
        ],
        "alternatives": [{"id": 1, "values": {"trip_cost": 1}}, {"id": 2, "values": {"trip_cost": 2}}],
    }
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 200
    assert "beach" not in r.json()["weights"]


def test_rank_endpoint_all_zero_weights_422(client, auth) -> None:
    req = {
        "method": "topsis",
        "criteria": [{"code": "trip_cost", "weight": 0, "direction": "min"}],
        "alternatives": [{"id": 1, "values": {"trip_cost": 1}}],
    }
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


def test_rank_endpoint_negative_weight_422(client, auth) -> None:
    req = dict(EXAMPLE_REQUEST)
    req["criteria"] = [{"code": "trip_cost", "weight": -1, "direction": "min"}]
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Ошибка в данных запроса")


def test_rank_endpoint_rounded_contributions_sum_to_score(client, auth) -> None:
    rng = np.random.default_rng(7)
    codes = ["trip_cost", "beach", "culture", "nature", "safety"]
    req = {
        "method": "topsis",
        "criteria": [
            {"code": c, "weight": int(w), "direction": "min" if c == "trip_cost" else "max"}
            for c, w in zip(codes, rng.integers(1, 6, 5), strict=True)
        ],
        "alternatives": [{"id": i, "values": {c: float(rng.uniform(1, 10)) for c in codes}} for i in range(30)],
    }
    body = client.post("/v1/rank", json=req, headers=auth).json()
    for alt in body["ranking"]:
        assert round(sum(alt["contributions"].values()), 4) == alt["score"]
