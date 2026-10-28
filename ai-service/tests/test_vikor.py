"""VIKOR: ручные эталоны (v = 0,5).

Пример 1 — проверочный пример 01-domain.md §7 (веса 5/2/4 → 5/11, 2/11, 4/11; min, max, max).
  f* = (600, 10, 9), f− = (900, 1, 5).
  d_ij = w_j (f*_j − x_ij)/(f*_j − f−_j):
                стоимость          пляж               культура
    Барселона   5/11·1   = 0,454545  2/11·2/9 = 0,040404  0
    Анталья     0                    0                    4/11·1 = 0,363636
    Прага       5/11·1/6 = 0,075758  2/11·1   = 0,181818  0
  S = Σ d: Барселона 98/198 = 0,494949; Анталья 72/198 = 0,363636; Прага 51/198 = 0,257576.
  R = max d: Барселона 90/198 = 0,454545; Анталья 0,363636; Прага 36/198 = 0,181818.
  S* = 51/198, S− = 98/198; R* = 36/198, R− = 90/198.
  Q = 0,5 (S − S*)/(S− − S*) + 0,5 (R − R*)/(R− − R*):
    Барселона 0,5 + 0,5 = 1; Анталья 0,5·21/47 + 0,5·36/54 = 0,223404 + 0,333333 = 0,556738; Прага 0.
  Ранг: Прага (1), Анталья (2), Барселона (3) — VIKOR расходится с TOPSIS/SAW (у них лидер — Анталья).
  DQ = 1/(3 − 1) = 0,5; C1: 0,556738 − 0 ≥ 0,5 — да; C2: Прага лучшая и по S, и по R — да.
  Компромиссное множество — {Прага}. score = 1 − Q: Прага 1, Анталья 0,443262, Барселона 0.
  Вклады Праги: (w − d) = (25/66, 0, 24/66), Σ = 49/66 → 1·(25/49, 0, 24/49) = (0,510204; 0; 0,489796).

Пример 2 — не выполнено C1: два max-критерия, веса 1:1 (0,5; 0,5).
  A1 (10, 0), A2 (0, 10), A3 (6, 6), A4 (5,5; 6); f* = (10, 10), f− = (0, 0); d = 0,5 (10 − x)/10.
  A1: d = (0; 0,5)   S 0,5   R 0,5
  A2: d = (0,5; 0)   S 0,5   R 0,5
  A3: d = (0,2; 0,2) S 0,4   R 0,2
  A4: d = (0,225; 0,2) S 0,425 R 0,225
  Q: A1 = A2 = 1; A3 = 0; A4 = 0,5·0,025/0,1 + 0,5·0,025/0,3 = 0,125 + 0,041667 = 0,166667.
  Порядок: A3, A4, A1, A2 (A1 и A2 равны — по id). DQ = 1/3: Q(A4) − Q(A3) = 0,1667 < 1/3 → C1 нет;
  C2 да (A3 лучшая по S и R). Компромиссное множество: Q − Q(a1) < DQ → {A3, A4}.

Пример 3 — не выполнено C2: два max-критерия, веса 1:1.
  A1 (1, 10), A2 (9, 1), A3 (2, 2), A4 (10, 0); f* = (10, 10), f− = (1, 0).
  d1 = 0,5 (10 − x)/9, d2 = 0,5 (10 − x)/10:
  A1: (0,5; 0)        S 0,5       R 0,5
  A2: (1/18; 0,45)    S 0,505556  R 0,45
  A3: (4/9; 0,4)      S 0,844444  R 0,444444
  A4: (0; 0,5)        S 0,5       R 0,5
  S* = 0,5, S− = 0,844444 (ΔS = 31/90); R* = 4/9, R− = 0,5 (ΔR = 1/18).
  Q: A1 = 0 + 0,5·1 = 0,5; A2 = 0,5·(1/180)/(31/90) + 0,5·(1/180)/(1/18) = 1/124 + 0,05 = 0,058065;
     A3 = 0,5 + 0 = 0,5; A4 = 0,5.
  Лидер A2, но лучший по S — A1/A4, по R — A3 → C2 нет; C1: 0,5 − 0,058065 ≥ 1/3 — да.
  Компромиссное множество — {a1, a2} = {A2, A1}.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.methods.vikor import vikor
from tests.test_topsis import EXAMPLE_DIRS, EXAMPLE_IDS, EXAMPLE_MATRIX, EXAMPLE_REQUEST, EXAMPLE_WEIGHTS


def test_example1_s_r_q() -> None:
    res = vikor(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    assert res.best == pytest.approx([600, 10, 9]) and res.worst == pytest.approx([900, 1, 5])
    assert res.regret == pytest.approx(
        np.array([[5 / 11, 4 / 99, 0.0], [0.0, 0.0, 4 / 11], [5 / 66, 2 / 11, 0.0]]), abs=1e-12
    )
    assert res.s == pytest.approx([98 / 198, 72 / 198, 51 / 198])
    assert res.r == pytest.approx([90 / 198, 72 / 198, 36 / 198])
    assert res.q == pytest.approx([1.0, 0.5 * 21 / 47 + 0.5 * 36 / 54, 0.0])
    assert res.q[1] == pytest.approx(0.556738, abs=1e-6)
    assert [EXAMPLE_IDS[i] for i in res.order] == [3, 2, 1]


def test_example1_conditions_and_scores() -> None:
    res = vikor(EXAMPLE_MATRIX, EXAMPLE_WEIGHTS, EXAMPLE_DIRS, EXAMPLE_IDS)
    assert res.dq == pytest.approx(0.5)
    assert res.c1 is True and res.c2 is True
    assert [EXAMPLE_IDS[i] for i in res.compromise] == [3]
    assert res.scores == pytest.approx([0.0, 0.443262, 1.0], abs=1e-6)
    assert res.contributions[2] == pytest.approx([25 / 49, 0.0, 24 / 49])
    assert res.contributions[1] == pytest.approx([0.443262 * 5 / 7, 0.443262 * 2 / 7, 0.0], abs=1e-6)
    assert res.contributions.sum(axis=1) == pytest.approx(res.scores, abs=1e-12)


def test_example2_c1_fails() -> None:
    res = vikor([[10, 0], [0, 10], [6, 6], [5.5, 6]], [1, 1], ["max", "max"], [1, 2, 3, 4])
    assert res.s == pytest.approx([0.5, 0.5, 0.4, 0.425])
    assert res.r == pytest.approx([0.5, 0.5, 0.2, 0.225])
    assert res.q == pytest.approx([1.0, 1.0, 0.0, 1 / 6])
    assert [[1, 2, 3, 4][i] for i in res.order] == [3, 4, 1, 2]
    assert res.dq == pytest.approx(1 / 3)
    assert res.c1 is False and res.c2 is True
    assert [[1, 2, 3, 4][i] for i in res.compromise] == [3, 4]


def test_example3_c2_fails() -> None:
    res = vikor([[1, 10], [9, 1], [2, 2], [10, 0]], [1, 1], ["max", "max"], [1, 2, 3, 4])
    assert res.s == pytest.approx([0.5, 0.5 + 1 / 180, 0.5 * 8 / 9 + 0.4, 0.5])
    assert res.r == pytest.approx([0.5, 0.45, 4 / 9, 0.5])
    assert res.q == pytest.approx([0.5, 1 / 124 + 0.05, 0.5, 0.5])
    assert res.q[1] == pytest.approx(0.058065, abs=1e-6)
    assert res.c1 is True and res.c2 is False
    assert [[1, 2, 3, 4][i] for i in res.compromise] == [2, 1]


def test_contributions_sum_random() -> None:
    rng = np.random.default_rng(7)
    x = rng.uniform(0, 10, size=(12, 5))
    res = vikor(x, [1, 2, 3, 4, 5], ["min", "max", "max", "min", "max"])
    assert res.contributions.sum(axis=1) == pytest.approx(res.scores, abs=1e-12)
    assert np.all(res.q >= -1e-12) and np.all(res.q <= 1 + 1e-12)
    assert np.all(res.contributions >= -1e-12)


def test_equal_bounds_and_single_alternative() -> None:
    # Одинаковые значения по критерию → d = 0; все альтернативы равны → Q = 0, порядок по id.
    res = vikor([[5, 1], [5, 1]], [1, 1], ["max", "min"], ids=[8, 2])
    assert res.regret == pytest.approx(np.zeros((2, 2)))
    assert res.q == pytest.approx([0.0, 0.0])
    assert [[8, 2][i] for i in res.order] == [2, 8]
    single = vikor([[3, 4]], [1, 1], ["max", "max"])
    assert single.scores == pytest.approx([1.0]) and single.c1 and single.c2 and single.compromise == [0]


def test_invalid_v() -> None:
    with pytest.raises(ValueError):
        vikor([[1, 2]], [1, 1], ["max", "max"], v=1.5)


def test_rank_endpoint_vikor(diploma_client, auth) -> None:
    body = diploma_client.post("/v1/rank", json={**EXAMPLE_REQUEST, "method": "vikor"}, headers=auth).json()
    assert [r["id"] for r in body["ranking"]] == [3, 2, 1]
    info = body["vikor"]
    assert info["S"] == {"3": 0.2576, "2": 0.3636, "1": 0.4949}
    assert info["R"]["1"] == pytest.approx(0.4545) and info["Q"]["2"] == pytest.approx(0.5567)
    assert info["dq"] == 0.5 and info["c1"] is True and info["c2"] is True
    assert info["compromise_set"] == [3]
    for row in body["ranking"]:
        assert sum(row["contributions"].values()) == pytest.approx(row["score"], abs=1e-9)
        assert row["score"] == pytest.approx(1 - row["Q"], abs=1e-4)
