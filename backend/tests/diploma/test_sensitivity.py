"""Анализ чувствительности, снимок матрицы и «что если» (контракт 08 §3)."""

import httpx
import pytest
from sqlalchemy import text

from app.db import get_session_factory
from tests.diploma.conftest import make_profile, make_run, table_counts
from tests.fake_ai import FakeAIService


async def test_run_matrix_saved(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    async with get_session_factory()() as s:
        matrix = (
            await s.execute(text("SELECT matrix FROM run_matrix WHERE run_id = :r"), {"r": run["run_id"]})
        ).scalar_one()
    assert [c["code"] for c in matrix["criteria"]] == [c["code"] for c in run["criteria"]]
    assert matrix["criteria"][0]["weight"] == 5  # важность 0–5 профиля (trip_cost)
    assert {a["id"] for a in matrix["alternatives"]} == {r["city"]["id"] for r in run["results"]}
    antalya = next(r for r in run["results"] if r["city"]["name"] == "Анталья")
    alt = next(a for a in matrix["alternatives"] if a["id"] == antalya["city"]["id"])
    assert alt["values"]["trip_cost"] == 3315


async def test_sensitivity_cached(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    url = f"/api/recommendations/{run['run_id']}/sensitivity"
    resp = await client.get(url, headers=tourist)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["method"] == "topsis" and body["leader"] == run["results"][0]["city"]["id"]
    assert 0 <= body["stability"] <= 1 and len(body["criteria"]) == len(run["criteria"])
    first = body["criteria"][0]
    assert first["name"] == "Стоимость поездки" and first["low"] <= first["weight"] <= first["high"]
    assert {c["name"] for c in body["cities"]} == {"Анталья", "Батуми", "Стамбул"}
    assert len(body["curves"][first["code"]]) == 21
    calls = fake_ai.calls.count("/v1/sensitivity")
    again = await client.get(url, headers=tourist)
    assert again.json() == body and fake_ai.calls.count("/v1/sensitivity") == calls  # из кэша run_sensitivity
    saw = await client.get(url, params={"method": "saw"}, headers=tourist)
    assert saw.status_code == 200 and saw.json()["method"] == "saw"
    bad = await client.get(url, params={"method": "electre"}, headers=tourist)
    assert bad.status_code == 400 and bad.json()["code"] == "method_unavailable"
    fake_ai.down.add("/v1/sensitivity")
    vikor = await client.get(url, params={"method": "vikor"}, headers=tourist)
    assert vikor.status_code == 503 and vikor.json()["code"] == "ai_unavailable"


async def test_sensitivity_needs_two_cities(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist, constraints={"max_flight_hours": 2.5}))
    resp = await client.get(f"/api/recommendations/{run['run_id']}/sensitivity", headers=tourist)
    assert resp.status_code == 400 and resp.json()["code"] == "not_enough_alternatives"


async def test_what_if_does_not_write(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    url = f"/api/recommendations/{run['run_id']}/what-if"
    before = await table_counts()
    # Все веса — 0, кроме культуры: рейтинг определяется только ею.
    weights = {c["code"]: 0 for c in run["criteria"]}
    weights["culture"] = 5
    resp = await client.post(url, json={"weights": weights}, headers=tourist)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [c["code"] for c in body["criteria"]] == ["culture"] and body["criteria"][0]["weight"] == 1
    assert body["results"][0]["city"]["name"] == "Стамбул"  # культура 9 — лучший
    assert {v["criterion_code"] for v in body["results"][0]["values"]} == {"culture"}
    assert await table_counts() == before  # ни запуск, ни журнал ИИ не изменились

    normalized = await client.post(
        url, json={"weights_normalized": {"trip_cost": 1.0}, "method": "saw"}, headers=tourist
    )
    assert normalized.status_code == 200 and normalized.json()["method"] == "saw"
    share = {c["code"]: c["weight"] for c in normalized.json()["criteria"]}
    assert share["trip_cost"] > max(v for k, v in share.items() if k != "trip_cost")
    assert sum(share.values()) == pytest.approx(1, abs=1e-3)
    replay = (await client.get(f"/api/recommendations/{run['run_id']}", headers=tourist)).json()
    assert replay == run


async def test_what_if_validation(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    url = f"/api/recommendations/{run['run_id']}/what-if"
    both = await client.post(
        url, json={"weights": {"culture": 1}, "weights_normalized": {"culture": 1}}, headers=tourist
    )
    assert both.status_code == 422
    unknown = await client.post(url, json={"weights": {"nightlife": 3}}, headers=tourist)
    assert unknown.json()["fields"] == {"weights.nightlife": "Критерий не участвовал в этом подборе"}
    out_of_range = await client.post(url, json={"weights": {"culture": 7}}, headers=tourist)
    assert out_of_range.json()["fields"] == {"weights.culture": "Важность — целое число от 0 до 5"}
    zero = await client.post(url, json={"weights": {c["code"]: 0 for c in run["criteria"]}}, headers=tourist)
    assert zero.json()["fields"] == {"weights": "Укажите важность хотя бы одного критерия (больше 0)"}
    other = await client.post(
        "/api/auth/register", json={"email": "w@example.by", "password": "Secret123", "full_name": "Другой"}
    )
    foreign = await client.post(
        url, json={"weights": {"culture": 1}}, headers={"Authorization": f"Bearer {other.json()['access_token']}"}
    )
    assert foreign.status_code == 404
