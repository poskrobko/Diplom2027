"""Анализ чувствительности: границы устойчивости лидера (аналитически для SAW и перебором для TOPSIS/VIKOR)."""

from __future__ import annotations

import numpy as np
import pytest

from app.methods.saw import linear_normalize
from app.methods.sensitivity import SCORERS, reweight, sensitivity
from tests.test_topsis import EXAMPLE_DIRS, EXAMPLE_IDS, EXAMPLE_MATRIX, EXAMPLE_REQUEST, EXAMPLE_WEIGHTS

PRECISION = 1e-3


def _leader(method: str, x, w, dirs, ids) -> int:
    _, order = SCORERS[method](np.asarray(x, dtype=float), w, dirs, ids)
    return int(order[0])


def _brute_boundaries(method: str, x, weights, dirs, ids, k: int, fine: float = 1e-4) -> tuple[float, float]:
    """Перебор с мелким шагом: ближайшие к текущему весу точки, где лидер ещё прежний."""
    w = np.asarray(weights, dtype=float) / np.sum(weights)
    lead = _leader(method, x, w, dirs, ids)
    cur = float(w[k])
    high = cur
    for t in np.arange(cur, 1.0 + fine / 2, fine):
        if _leader(method, x, reweight(w, k, min(float(t), 1.0)), dirs, ids) != lead:
            break
        high = min(float(t), 1.0)
    low = cur
    for t in np.arange(cur, -fine / 2, -fine):
        if _leader(method, x, reweight(w, k, max(float(t), 0.0)), dirs, ids) != lead:
            break
        low = max(float(t), 0.0)
    return low, high


def test_reweight_keeps_sum_and_proportions() -> None:
    w = np.array([0.5, 0.3, 0.2])
    out = reweight(w, 0, 0.8)
    assert out.sum() == pytest.approx(1.0) and out[0] == 0.8
    assert out[1] / out[2] == pytest.approx(0.3 / 0.2)
    assert reweight(np.array([1.0]), 0, 0.4) == pytest.approx([0.4])


def test_saw_boundaries_match_analytic() -> None:
    # SAW линеен по весу: score_i(t) = t·a_i + (1 − t)·b_i, где a_i = r_ik, b_i = Σ_{j≠k} w_j r_ij / (1 − w_k).
    x = np.asarray(EXAMPLE_MATRIX, dtype=float)
    w = np.asarray(EXAMPLE_WEIGHTS, dtype=float) / 11
    r = linear_normalize(x, np.array([d == "max" for d in EXAMPLE_DIRS]))
    res = sensitivity(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS, SCORERS["saw"])
    lead = EXAMPLE_IDS.index(res.leader)
    for c in res.criteria:
        k = c.index
        a = r[:, k]
        b = (r @ w - w[k] * r[:, k]) / (1 - w[k])
        crossings_up, crossings_down = [], []
        for i in range(3):
            if i == lead:
                continue
            slope = (a[i] - b[i]) - (a[lead] - b[lead])
            if abs(slope) < 1e-15:
                continue
            t = (b[lead] - b[i]) / slope  # точка, где прямые i и лидера пересекаются
            if c.weight < t <= 1 and slope > 0:
                crossings_up.append(t)
            if 0 <= t < c.weight and slope < 0:
                crossings_down.append(t)
        expected_high = min(crossings_up, default=1.0)
        expected_low = max(crossings_down, default=0.0)
        assert c.high == pytest.approx(expected_high, abs=PRECISION)
        assert c.low == pytest.approx(expected_low, abs=PRECISION)


@pytest.mark.parametrize("method", ["topsis", "saw", "vikor"])
def test_boundaries_brute_force(method: str) -> None:
    res = sensitivity(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS, SCORERS[method])
    w = np.asarray(EXAMPLE_WEIGHTS, dtype=float) / 11
    lead = EXAMPLE_IDS.index(res.leader)
    for c in res.criteria:
        low, high = _brute_boundaries(method, EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS, c.index)
        assert c.low == pytest.approx(low, abs=PRECISION) and c.high == pytest.approx(high, abs=PRECISION)
        # Внутри интервала лидер не меняется (перебор по 400 точкам).
        for t in np.linspace(c.low, c.high, 400):
            assert _leader(method, EXAMPLE_MATRIX, reweight(w, c.index, float(t)), EXAMPLE_DIRS, EXAMPLE_IDS) == lead
        # За границей — указанный новый лидер.
        if c.leader_above is not None:
            t = min(1.0, c.high + 2e-4)
            new = _leader(method, EXAMPLE_MATRIX, reweight(w, c.index, t), EXAMPLE_DIRS, EXAMPLE_IDS)
            assert EXAMPLE_IDS[new] == c.leader_above
        else:
            assert c.high == 1.0
        if c.leader_below is not None:
            t = max(0.0, c.low - 2e-4)
            new = _leader(method, EXAMPLE_MATRIX, reweight(w, c.index, t), EXAMPLE_DIRS, EXAMPLE_IDS)
            assert EXAMPLE_IDS[new] == c.leader_below
        else:
            assert c.low == 0.0


def test_topsis_reference_values() -> None:
    res = sensitivity(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    assert res.leader == 2  # Анталья
    cost, beach, culture = res.criteria
    # Лидер в примере неустойчив: при снижении веса стоимости/пляжа лидирует Барселона/Прага.
    assert cost.leader_below == 1 and cost.leader_above is None and cost.high == 1.0
    assert beach.leader_below == 3
    assert culture.leader_above == 1 and culture.low == 0.0
    for c in res.criteria:
        assert c.margin == pytest.approx(min(c.weight - c.low if c.leader_below else 1, c.high - c.weight
                                             if c.leader_above else 1))
    assert res.stability == pytest.approx(sum(c.margin >= 0.05 for c in res.criteria) / 3)


def test_random_topsis_brute_force() -> None:
    rng = np.random.default_rng(11)
    x = rng.uniform(1, 10, size=(8, 4))
    weights = [3, 1, 4, 2]
    dirs = ["min", "max", "max", "max"]
    ids = list(range(100, 108))
    res = sensitivity(x, weights, dirs, ids, step=0.02)
    for c in res.criteria:
        low, high = _brute_boundaries("topsis", x, weights, dirs, ids, c.index)
        assert c.low == pytest.approx(low, abs=PRECISION) and c.high == pytest.approx(high, abs=PRECISION)


def test_single_criterion_and_single_alternative() -> None:
    res = sensitivity([[1.0], [2.0]], [3], ["max"], [1, 2])
    c = res.criteria[0]
    assert (c.low, c.high, c.leader_below, c.leader_above, c.margin) == (0.0, 1.0, None, None, 1.0)
    one = sensitivity([[1.0, 2.0]], [1, 1], ["max", "min"], ["a"])
    assert one.leader == "a" and one.stability == 1.0


def test_curves_shape() -> None:
    res = sensitivity(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    for c in res.criteria:
        assert len(c.curve) == 21 and c.curve[0][0] == 0.0 and c.curve[-1][0] == 1.0
        assert set(c.curve[0][1]) == {1, 2, 3}


def test_invalid_step() -> None:
    with pytest.raises(ValueError):
        sensitivity(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS, step=0)


def test_endpoint_skips_zero_weight(diploma_client, auth) -> None:
    req = {**EXAMPLE_REQUEST, "method": "topsis"}
    req["criteria"] = [*req["criteria"], {"code": "nightlife", "weight": 0, "direction": "max"}]
    body = diploma_client.post("/v1/sensitivity", json=req, headers=auth).json()
    assert body["method"] == "topsis" and body["leader"] == 2
    assert [c["code"] for c in body["criteria"]] == ["trip_cost", "beach", "culture"]
    assert "nightlife" not in body["curves"]
    assert body["criteria"][0]["weight"] == pytest.approx(0.4545)
    assert set(body["curves"]["beach"][0]["scores"]) == {"1", "2", "3"}
    assert 0 <= body["stability"] <= 1


def test_endpoint_methods(diploma_client, auth) -> None:
    body = diploma_client.post("/v1/sensitivity", json={**EXAMPLE_REQUEST, "method": "vikor"}, headers=auth).json()
    assert body["leader"] == 3
    r = diploma_client.post("/v1/sensitivity", json={**EXAMPLE_REQUEST, "method": "ahp"}, headers=auth)
    assert r.status_code == 400 and r.json()["code"] == "method_unavailable"
    r = diploma_client.post("/v1/sensitivity", json={**EXAMPLE_REQUEST, "step": 0}, headers=auth)
    assert r.status_code == 422


def test_endpoint_respects_method_flags(make_client, auth) -> None:
    c = make_client(features={"sensitivity": True})
    r = c.post("/v1/sensitivity", json={**EXAMPLE_REQUEST, "method": "saw"}, headers=auth)
    assert r.status_code == 400  # SAW выключен — анализ по нему недоступен
    assert c.post("/v1/sensitivity", json=EXAMPLE_REQUEST, headers=auth).status_code == 200
