"""SAW, VIKOR и сводный рейтинг в подборе (контракт 08 §1)."""

import httpx
import pytest
from sqlalchemy import text

from app.db import get_session_factory
from app.features.methods.service import compromise_set
from tests.conftest import make_user
from tests.diploma.conftest import make_profile, make_run
from tests.fake_ai import FakeAIService
from tests.fake_ai_diploma import saw, vikor


def test_saw_and_vikor_reference() -> None:
    """Эталон фейка на проверочном примере контракта 01 §7."""
    criteria = [
        {"code": "cost", "weight": 5, "direction": "min"},
        {"code": "beach", "weight": 2, "direction": "max"},
        {"code": "culture", "weight": 4, "direction": "max"},
    ]
    alts = [
        {"id": 1, "values": {"cost": 900, "beach": 8, "culture": 9}},
        {"id": 2, "values": {"cost": 600, "beach": 10, "culture": 5}},
        {"id": 3, "values": {"cost": 650, "beach": 1, "culture": 9}},
    ]
    s = saw(criteria, alts)
    for row in s["ranking"]:
        assert sum(row["contributions"].values()) == pytest.approx(row["score"])
    v = vikor(criteria, alts)
    assert v["vikor"]["dq"] == pytest.approx(0.5)
    for row in v["ranking"]:
        assert sum(row["contributions"].values()) == pytest.approx(row["score"])


def test_compromise_set_rules() -> None:
    ranked = [(5, 0.9), (7, 0.7), (9, 0.2)]  # Q = 0.1, 0.3, 0.8; DQ = 0.5
    assert compromise_set(ranked, True, True) == [5]
    assert compromise_set(ranked, False, True) == [5, 7]
    assert compromise_set(ranked, True, False) == [5, 7]
    assert compromise_set([(5, 1.0)], None, None) == [5]


async def test_recommendation_with_consensus(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    assert "/v1/rank/consensus" in fake_ai.calls and "/v1/rank" not in fake_ai.calls
    assert run["method"] == "topsis" and len(run["results"]) == 3
    methods = {m["code"]: m for m in run["methods"]}
    assert list(methods) == ["topsis", "saw", "vikor"]
    assert methods["saw"]["name"] == "SAW" and len(methods["saw"]["results"]) == 3
    # Основной рейтинг совпадает с TOPSIS из сводного расчёта.
    assert [r["city"]["id"] for r in run["results"]] == [r["city_id"] for r in methods["topsis"]["results"]]
    vk = methods["vikor"]["vikor"]
    assert set(vk) == {"c1", "c2", "compromise_set"} and vk["compromise_set"]
    assert {c["rank"] for c in run["consensus"]} == {1, 2, 3}
    first = run["consensus"][0]
    assert set(first["ranks"]) == {"topsis", "saw", "vikor"}
    assert first["borda"] == sum(3 - r for r in first["ranks"].values())
    assert 0 <= run["agreement"]["kendall_w"] <= 1 and isinstance(run["agreement"]["same_leader"], bool)

    replay = await client.get(f"/api/recommendations/{run['run_id']}", headers=tourist)
    assert replay.json() == run

    async with get_session_factory()() as s:
        counts = (
            await s.execute(
                text(
                    "SELECT (SELECT count(*) FROM run_method_results), (SELECT count(*) FROM run_method_criteria),"
                    " (SELECT count(*) FROM run_consensus), (SELECT count(*) FROM run_agreement)"
                )
            )
        ).one()
    n_criteria = len(run["criteria"])
    assert tuple(counts) == (9, 9 * n_criteria, 3, 1)


async def test_method_details(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    for code in ("topsis", "saw", "vikor"):
        resp = await client.get(f"/api/recommendations/{run['run_id']}/methods/{code}", headers=tourist)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["code"] == code and len(body["results"]) == 3
        for r in body["results"]:
            if code != "topsis":  # у фейкового TOPSIS вклады не масштабированы на C_i
                assert sum(v["contribution"] for v in r["values"]) == pytest.approx(r["score"], abs=1e-3)
            assert {v["criterion_code"] for v in r["values"]} == {c["code"] for c in body["criteria"]}
        summary = next(m for m in run["methods"] if m["code"] == code)
        assert [r["city"]["id"] for r in body["results"]] == [r["city_id"] for r in summary["results"]]
    topsis = (await client.get(f"/api/recommendations/{run['run_id']}/methods/topsis", headers=tourist)).json()
    assert [r["score"] for r in topsis["results"]] == [r["score"] for r in run["results"]]
    assert topsis["vikor"] is None
    bad = await client.get(f"/api/recommendations/{run['run_id']}/methods/electre", headers=tourist)
    assert bad.status_code == 400 and bad.json()["code"] == "method_unavailable"
    other = await make_user(client, "other@example.by")
    foreign = await client.get(f"/api/recommendations/{run['run_id']}/methods/saw", headers=other)
    assert foreign.status_code == 404


async def test_single_candidate_and_ai_down(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    # Перелёт не дольше 2,5 ч — остаётся один город: методы не вызываются.
    pid = await make_profile(client, tourist, constraints={"max_flight_hours": 2.5})
    run = await make_run(client, tourist, pid)
    assert len(run["results"]) == 1 and run["results"][0]["score"] == 1
    assert all(m["results"][0]["rank"] == 1 for m in run["methods"])
    assert run["agreement"] == {"same_leader": True, "kendall_w": 1.0}
    assert "/v1/rank/consensus" not in fake_ai.calls

    fake_ai.down.add("/v1/rank/consensus")
    resp = await client.post(
        "/api/recommendations", json={"profile_id": await make_profile(client, tourist, name="Б")}, headers=tourist
    )
    assert resp.status_code == 503 and resp.json()["code"] == "ai_unavailable"
