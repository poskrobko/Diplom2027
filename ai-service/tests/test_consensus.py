"""Сводный рейтинг Борда и W Кендалла: ручной пример и эндпоинт /v1/rank/consensus.

Проверочный пример 01-domain.md §7 (m = 3 альтернативы, k = 3 метода):
            TOPSIS  SAW  VIKOR   очки Борда (m − rank)    сумма
  Анталья     1      1     2        2 + 2 + 1                5
  Барселона   2      2     3        1 + 1 + 0                2
  Прага       3      3     1        0 + 0 + 2                2
  Барселона и Прага равны по сумме → лучший ранг TOPSIS: Барселона (2) выше Праги (3).
  Сводный рейтинг: Анталья, Барселона, Прага.

W Кендалла: суммы рангов R = (4, 7, 7), среднее k(n + 1)/2 = 6, S = 4 + 1 + 1 = 6,
  W = 12·S / (k²(n³ − n)) = 72 / (9·24) = 1/3.
"""

from __future__ import annotations

import pytest

from app.methods.consensus import borda, kendall_w
from tests.test_topsis import EXAMPLE_REQUEST

RANKS = {
    "topsis": {"Анталья": 1, "Барселона": 2, "Прага": 3},
    "saw": {"Анталья": 1, "Барселона": 2, "Прага": 3},
    "vikor": {"Анталья": 2, "Барселона": 3, "Прага": 1},
}
IDS = ["Барселона", "Анталья", "Прага"]


def test_borda_hand_example() -> None:
    rows = borda(RANKS, IDS)
    assert [(r.id, r.rank, r.borda) for r in rows] == [("Анталья", 1, 5), ("Барселона", 2, 2), ("Прага", 3, 2)]
    assert rows[0].ranks == {"topsis": 1, "saw": 1, "vikor": 2}


def test_borda_tie_break_without_topsis() -> None:
    ranks = {"saw": {1: 1, 2: 2}, "vikor": {1: 2, 2: 1}}
    # Суммы равны (1 и 1) → лучший ранг первого метода (saw): альтернатива 1.
    assert [r.id for r in borda(ranks, [2, 1])] == [1, 2]


def test_kendall_w_hand_example() -> None:
    matrix = [[RANKS[m][a] for a in IDS] for m in RANKS]
    assert kendall_w(matrix) == pytest.approx(1 / 3)


def test_kendall_w_full_agreement_and_degenerate() -> None:
    assert kendall_w([[1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4]]) == pytest.approx(1.0)
    # Два метода с противоположным порядком: S = 0 → W = 0.
    assert kendall_w([[1, 2, 3], [3, 2, 1]]) == pytest.approx(0.0)
    assert kendall_w([[1], [1]]) == 1.0
    assert kendall_w([[2, 1, 3]]) == 1.0


def test_borda_validates_ranks() -> None:
    with pytest.raises(ValueError):
        borda({"topsis": {1: 1}}, [1, 2])
    with pytest.raises(ValueError):
        borda({}, [1])


def test_consensus_endpoint(diploma_client, auth) -> None:
    req = {k: v for k, v in EXAMPLE_REQUEST.items() if k != "method"} | {"methods": ["topsis", "saw", "vikor"]}
    body = diploma_client.post("/v1/rank/consensus", json=req, headers=auth).json()
    assert set(body["by_method"]) == {"topsis", "saw", "vikor"}
    assert body["by_method"]["vikor"]["vikor"]["compromise_set"] == [3]
    assert body["consensus"] == [
        {"id": 2, "rank": 1, "borda": 5, "ranks": {"topsis": 1, "saw": 1, "vikor": 2}},
        {"id": 1, "rank": 2, "borda": 2, "ranks": {"topsis": 2, "saw": 2, "vikor": 3}},
        {"id": 3, "rank": 3, "borda": 2, "ranks": {"topsis": 3, "saw": 3, "vikor": 1}},
    ]
    assert body["agreement"] == {"same_leader": False, "kendall_w": 0.3333}


def test_consensus_default_methods_and_errors(diploma_client, auth) -> None:
    req = {k: v for k, v in EXAMPLE_REQUEST.items() if k != "method"}
    body = diploma_client.post("/v1/rank/consensus", json=req, headers=auth).json()
    assert list(body["by_method"]) == ["topsis", "saw", "vikor"]
    r = diploma_client.post("/v1/rank/consensus", json=req | {"methods": ["topsis", "ahp"]}, headers=auth)
    assert r.status_code == 400 and r.json()["code"] == "method_unavailable"
    r = diploma_client.post("/v1/rank/consensus", json=req | {"methods": ["topsis", "topsis"]}, headers=auth)
    assert r.status_code == 422


def test_consensus_only_saw_enabled(make_client, auth) -> None:
    # Включён только SAW: эндпоинт есть, VIKOR недоступен.
    c = make_client(features={"saw": True})
    req = {k: v for k, v in EXAMPLE_REQUEST.items() if k != "method"}
    body = c.post("/v1/rank/consensus", json=req, headers=auth).json()
    assert list(body["by_method"]) == ["topsis", "saw"]
    assert body["agreement"] == {"same_leader": True, "kendall_w": 1.0}
    r = c.post("/v1/rank/consensus", json=req | {"methods": ["vikor"]}, headers=auth)
    assert r.status_code == 400
