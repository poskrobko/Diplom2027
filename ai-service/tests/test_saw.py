"""SAW: ручной эталон на проверочном примере 01-domain.md §7 и граничные случаи.

Пример: стоимость (min, вес 5), пляж (max, 2), культура (max, 4); w = 5/11, 2/11, 4/11.
             стоимость  пляж  культура
  Барселона     900       8      9
  Анталья       600      10      5
  Прага         650       1      9

Линейная нормализация: min — 600 / x; max — x / max.
  Барселона: 600/900 = 0,666667; 8/10 = 0,8; 9/9 = 1
  Анталья:   600/600 = 1;        10/10 = 1;  5/9 = 0,555556
  Прага:     600/650 = 0,923077; 1/10 = 0,1; 9/9 = 1
Балл = Σ w_j r_ij:
  Барселона: (5·2/3 + 2·0,8 + 4·1)/11 = 8,933333/11 = 0,812121
  Анталья:   (5·1 + 2·1 + 4·5/9)/11  = 9,222222/11 = 0,838384
  Прага:     (5·12/13 + 2·0,1 + 4)/11 = 8,815385/11 = 0,801399
Ранжирование: Анталья (1), Барселона (2), Прага (3) — как у TOPSIS.
Вклады Барселоны: 0,303030 + 0,145455 + 0,363636 = 0,812121.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.methods.saw import linear_normalize, saw
from tests.test_topsis import EXAMPLE_DIRS, EXAMPLE_IDS, EXAMPLE_MATRIX, EXAMPLE_REQUEST, EXAMPLE_WEIGHTS


def test_reference_example_hand_computed() -> None:
    res = saw(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    assert res.weights == pytest.approx([5 / 11, 2 / 11, 4 / 11])
    assert res.normalized == pytest.approx(
        np.array([[600 / 900, 0.8, 1.0], [1.0, 1.0, 5 / 9], [600 / 650, 0.1, 1.0]])
    )
    assert res.scores == pytest.approx([0.812121, 0.838384, 0.801399], abs=1e-6)
    assert [EXAMPLE_IDS[i] for i in res.order] == [2, 1, 3]
    assert res.contributions[0] == pytest.approx([0.303030, 0.145455, 0.363636], abs=1e-6)


def test_contributions_sum_equals_score() -> None:
    res = saw(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS)
    assert res.contributions.sum(axis=1) == pytest.approx(res.scores, abs=1e-12)


def test_zero_handling() -> None:
    x = np.array([[0.0, 0.0], [5.0, 0.0], [10.0, 0.0]])
    r = linear_normalize(x, np.array([False, True]))
    # min-критерий: x = 0 → 1, остальные min/x = 0; нулевой max-столбец → 0.
    assert r[:, 0] == pytest.approx([1.0, 0.0, 0.0])
    assert r[:, 1] == pytest.approx([0.0, 0.0, 0.0])


def test_negative_values_rejected() -> None:
    with pytest.raises(ValueError, match="неотрицательных"):
        saw([[-1, 2], [3, 4]], [1, 1], ["max", "max"])


def test_ties_by_id() -> None:
    res = saw([[5, 5], [5, 5]], [1, 1], ["max", "max"], ids=[9, 3])
    assert [[9, 3][i] for i in res.order] == [3, 9]


def test_rank_endpoint_saw(diploma_client, auth) -> None:
    req = {**EXAMPLE_REQUEST, "method": "saw"}
    body = diploma_client.post("/v1/rank", json=req, headers=auth).json()
    assert body["method"] == "saw"
    assert [r["id"] for r in body["ranking"]] == [2, 1, 3]
    top = body["ranking"][0]
    assert top["score"] == pytest.approx(0.8384, abs=1e-4)
    assert "d_plus" not in top and "ideal" not in body
    for row in body["ranking"]:
        assert sum(row["contributions"].values()) == pytest.approx(row["score"], abs=1e-9)


def test_saw_unavailable_in_coursework(client, auth) -> None:
    r = client.post("/v1/rank", json={**EXAMPLE_REQUEST, "method": "saw"}, headers=auth)
    assert r.status_code == 400 and r.json()["code"] == "method_unavailable"
