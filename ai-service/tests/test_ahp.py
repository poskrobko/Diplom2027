"""МАИ: эталон Саати, согласованные/несогласованные матрицы, подсказка, иерархия, n = 1, 2.

Эталон (классический пример Саати, 3 × 3):
      | 1    3    5 |
  A = | 1/3  1    3 |   w ≈ (0,637; 0,258; 0,105), λmax ≈ 3,039, CI ≈ 0,019, CR = CI/0,58 ≈ 0,033.
      | 1/5  1/3  1 |
Дополнительно сверяем со «справочным» собственным вектором numpy.linalg.eig.

Согласованная матрица: a_ij = w_i / w_j при w ∝ (8, 4, 2, 1) — отношения 2, 4, 8 лежат на шкале Саати;
  λmax = n = 4, CI = CR = 0, веса в точности (8, 4, 2, 1)/15.
Несогласованная: та же матрица, но a_14 = 1/8 вместо 8 («испорченная» пара) → CR > 0,1,
  подсказка указывает на пару (1, 4) и рекомендует 8 — значение, согласованное с остальными суждениями.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.methods.ahp import (
    RANDOM_INDEX,
    SAATY_SCALE,
    ahp,
    consistency,
    global_weights,
    matrix_from_upper,
    nearest_saaty,
    principal_eigenvector,
)

SAATY_UPPER = [[3, 5], [3]]
W_TRUE = np.array([8.0, 4.0, 2.0, 1.0])


def consistent_upper(w: np.ndarray) -> list[list[float]]:
    n = len(w)
    return [[float(w[i] / w[j]) for j in range(i + 1, n)] for i in range(n - 1)]


def test_saaty_reference_example() -> None:
    res = ahp(SAATY_UPPER, 3)
    assert res.weights == pytest.approx([0.637, 0.258, 0.105], abs=1e-3)
    assert res.lambda_max == pytest.approx(3.039, abs=1e-3)
    assert res.ci == pytest.approx(0.019, abs=1e-3)
    assert res.cr == pytest.approx(0.033, abs=1e-3)
    assert res.consistent and res.suggestion is None
    # Сверка со справочным решением задачи на собственные значения.
    values, vectors = np.linalg.eig(res.matrix)
    k = int(np.argmax(values.real))
    ref = np.abs(vectors[:, k].real)
    assert res.weights == pytest.approx(ref / ref.sum(), abs=1e-9)
    assert res.lambda_max == pytest.approx(values.real[k], abs=1e-9)
    assert res.iterations < 1000


def test_matrix_from_upper_reciprocal() -> None:
    a = matrix_from_upper([[3, 0.5, 2], [1 / 3, 1], [4]], 4)
    assert np.diag(a) == pytest.approx(np.ones(4))
    assert a * a.T == pytest.approx(np.ones((4, 4)))
    assert a[0, 2] == 0.5 and a[2, 0] == 2.0 and a[2, 3] == 4.0
    # Допускается n строк с пустой последней.
    assert matrix_from_upper([[2], []], 2) == pytest.approx(np.array([[1, 2], [0.5, 1]]))


@pytest.mark.parametrize(
    ("upper", "n"),
    [([[3, 5]], 3), ([[3], [3, 1]], 3), ([[10]], 2), ([[0.1]], 2), ([[0]], 2), ([[3, 5], [3], [1]], 3)],
)
def test_matrix_from_upper_invalid(upper, n) -> None:
    with pytest.raises(ValueError):
        matrix_from_upper(upper, n)


def test_consistent_matrix_cr_zero() -> None:
    res = ahp(consistent_upper(W_TRUE), 4)
    assert res.weights == pytest.approx(W_TRUE / W_TRUE.sum(), abs=1e-9)
    assert res.lambda_max == pytest.approx(4.0, abs=1e-9)
    assert res.ci == pytest.approx(0.0, abs=1e-9) and res.cr == pytest.approx(0.0, abs=1e-9)
    assert res.consistent and res.suggestion is None


@pytest.mark.parametrize(
    ("row", "k", "bad", "pair", "recommended"),
    [
        (0, 2, 1 / 8, (0, 3), 8.0),  # a_14 = 1/8 вместо 8
        (1, 0, 1 / 4, (1, 2), 2.0),  # a_23 = 1/4 вместо 2
        (0, 0, 1 / 9, (0, 1), 2.0),  # a_12 = 1/9 вместо 2
    ],
)
def test_inconsistent_matrix_suggestion(row, k, bad, pair, recommended) -> None:
    upper = consistent_upper(W_TRUE)
    upper[row][k] = bad
    res = ahp(upper, 4)
    assert res.cr > 0.10 and not res.consistent
    assert res.suggestion is not None
    assert (res.suggestion.row, res.suggestion.col) == pair
    assert res.suggestion.current == pytest.approx(bad)
    assert res.suggestion.recommended == pytest.approx(recommended)
    # Исправление по подсказке делает матрицу согласованной.
    upper[row][k] = res.suggestion.recommended
    assert ahp(upper, 4).cr == pytest.approx(0.0, abs=1e-9)


def test_small_n() -> None:
    one = ahp([], 1)
    assert one.weights == pytest.approx([1.0]) and one.cr == 0.0 and one.lambda_max == pytest.approx(1.0)
    two = ahp([[3]], 2)
    assert two.weights == pytest.approx([0.75, 0.25])
    assert two.lambda_max == pytest.approx(2.0) and two.ci == 0.0 and two.cr == 0.0 and two.consistent


def test_consistency_and_scale_helpers() -> None:
    assert consistency(5.0, 2) == (0.0, 0.0)
    ci, cr = consistency(4.27, 4)
    assert ci == pytest.approx(0.09) and cr == pytest.approx(0.1)
    assert RANDOM_INDEX[9] == 1.45
    assert len(SAATY_SCALE) == 17 and min(SAATY_SCALE) == pytest.approx(1 / 9) and max(SAATY_SCALE) == 9
    assert nearest_saaty(2.4) == 2.0 and nearest_saaty(2.5) == 3.0 and nearest_saaty(0.3) == pytest.approx(1 / 3)
    assert nearest_saaty(100) == 9.0 and nearest_saaty(0.01) == pytest.approx(1 / 9)


def test_power_method_converges() -> None:
    rng = np.random.default_rng(3)
    for n in range(3, 10):
        upper = [[float(rng.choice(SAATY_SCALE)) for _ in range(i + 1, n)] for i in range(n - 1)]
        a = matrix_from_upper(upper, n)
        w, lam, it = principal_eigenvector(a)
        assert w.sum() == pytest.approx(1.0) and np.all(w > 0)
        assert a @ w == pytest.approx(lam * w, rel=1e-6)
        assert lam >= n - 1e-9 and it <= 1000


HIERARCHY = {
    "cost": ["trip_cost", "flight_time"],
    "climate": ["climate_comfort", "beach"],
    "impressions": ["culture", "nature", "gastronomy", "nightlife", "interests_match"],
    "comfort": ["safety", "family_friendly"],
}


def test_global_weights_sum_to_one() -> None:
    groups = {"cost": 0.4, "climate": 0.3, "impressions": 0.2, "comfort": 0.1}
    local = {
        "cost": {"trip_cost": 0.75, "flight_time": 0.25},
        "climate": {"climate_comfort": 0.5, "beach": 0.5},
        "impressions": {c: 0.2 for c in HIERARCHY["impressions"]},
        "comfort": {"safety": 0.6, "family_friendly": 0.4},
    }
    gw = global_weights(groups, local, HIERARCHY)
    assert sum(gw.values()) == pytest.approx(1.0)
    assert gw["trip_cost"] == pytest.approx(0.3) and gw["nature"] == pytest.approx(0.04)
    # Группа из одного критерия без матрицы — локальный вес 1.
    assert global_weights({"a": 0.7, "b": 0.3}, {"a": {"x": 0.5, "y": 0.5}}, {"a": ["x", "y"], "b": ["z"]}) == {
        "x": pytest.approx(0.35), "y": pytest.approx(0.35), "z": pytest.approx(0.3)
    }
    with pytest.raises(ValueError):
        global_weights({"a": 1.0}, {}, {"a": ["x", "y"]})


def _request(groups_upper: list[list[float]]) -> dict:
    return {
        "matrices": [
            {"code": "groups", "items": list(HIERARCHY), "upper": groups_upper},
            {"code": "cost", "items": HIERARCHY["cost"], "upper": [[3]]},
            {"code": "climate", "items": HIERARCHY["climate"], "upper": [[1]]},
            {"code": "impressions", "items": HIERARCHY["impressions"],
             "upper": consistent_upper(np.array([4.0, 2.0, 2.0, 1.0, 4.0]))},
            {"code": "comfort", "items": HIERARCHY["comfort"], "upper": [[0.5]]},
        ],
        "hierarchy": {"groups": HIERARCHY},
    }


def test_ahp_endpoint_hierarchy(diploma_client, auth) -> None:
    body = diploma_client.post("/v1/ahp/weights", json=_request([[3, 0.5, 2], [1 / 3, 1], [4]]), headers=auth).json()
    assert body["consistent"] is True
    groups = body["matrices"][0]
    assert groups["code"] == "groups" and groups["consistent"] and groups["suggestion"] is None
    assert sum(groups["weights"].values()) == pytest.approx(1.0, abs=1e-5)
    assert set(body["global_weights"]) == {c for items in HIERARCHY.values() for c in items}
    assert sum(body["global_weights"].values()) == pytest.approx(1.0, abs=1e-5)
    cost = groups["weights"]["cost"]
    assert body["global_weights"]["trip_cost"] == pytest.approx(cost * 0.75, abs=1e-5)
    assert body["matrices"][3]["cr"] == pytest.approx(0.0, abs=1e-4)


def test_ahp_endpoint_inconsistent(diploma_client, auth) -> None:
    body = diploma_client.post("/v1/ahp/weights", json=_request([[9, 1 / 9, 9], [9, 1 / 9], [9]]), headers=auth).json()
    assert body["consistent"] is False
    groups = body["matrices"][0]
    assert groups["consistent"] is False and groups["cr"] > 0.1
    sug = groups["suggestion"]
    assert sug["row"] in HIERARCHY and sug["col"] in HIERARCHY
    assert sug["recommended"] in [round(v, 5) for v in SAATY_SCALE]


def test_ahp_endpoint_errors(diploma_client, auth) -> None:
    bad = _request([[3, 0.5, 2], [1 / 3, 1], [4]])
    bad["matrices"][0]["upper"] = [[3, 0.5], [1]]
    r = diploma_client.post("/v1/ahp/weights", json=bad, headers=auth)
    assert r.status_code == 422 and "groups" in r.json()["detail"]
    missing = _request([[3, 0.5, 2], [1 / 3, 1], [4]])
    missing["matrices"].pop(2)  # нет матрицы группы «climate» (2 критерия)
    r = diploma_client.post("/v1/ahp/weights", json=missing, headers=auth)
    assert r.status_code == 422 and "climate" in r.json()["detail"]
    single = {"matrices": [{"code": "hotel", "items": ["a", "b", "c"], "upper": SAATY_UPPER}]}
    body = diploma_client.post("/v1/ahp/weights", json=single, headers=auth).json()
    assert body["global_weights"]["a"] == pytest.approx(0.637, abs=1e-3)
    # Матрица отеля отдельно, с пустой иерархией (так её отправляет сервер).
    body = diploma_client.post("/v1/ahp/weights", json=single | {"hierarchy": {"groups": {}}}, headers=auth).json()
    assert body["global_weights"]["a"] == pytest.approx(0.637, abs=1e-3) and body["consistent"] is True
    r = diploma_client.post("/v1/ahp/weights", json={"matrices": single["matrices"] * 2}, headers=auth)
    assert r.status_code == 422
