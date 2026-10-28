"""Обоснование LLM (08 §5) и обучение профиля по оценке подборки (08 §6)."""

import json

import httpx
from sqlalchemy import text

from app.db import get_session_factory
from tests.diploma.conftest import city_id, make_profile, make_run
from tests.fake_ai import FakeAIService


async def test_explanation_llm_cached(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    url = f"/api/recommendations/{run['run_id']}/explanation"
    resp = await client.post(url, headers=tourist)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    leader = run["results"][0]["city"]["name"]
    assert body["mode"] == "llm" and leader in body["text"] and body["generated_at"]
    sent = json.loads(next(r for r in fake_ai.requests if r.url.path == "/v1/explain").content)
    assert [t["name"] for t in sent["top"]] == [r["city"]["name"] for r in run["results"][:3]]
    assert sent["method_name"] == "TOPSIS" and sent["excluded"] == [{"reason": "Требуется оформление визы", "count": 2}]
    assert "Стоимость поездки" in sent["profile"]["important_criteria"] and sent["template"] == run["explanation"]
    again = await client.post(url, headers=tourist)
    assert again.json() == body and fake_ai.calls.count("/v1/explain") == 1
    async with get_session_factory()() as s:
        row = (await s.execute(text("SELECT mode, model FROM run_explanations"))).one()
    assert tuple(row) == ("llm", "fake-model")


async def test_explanation_template_when_ai_down(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    fake_ai.down.add("/v1/explain")
    resp = (await client.post(f"/api/recommendations/{run['run_id']}/explanation", headers=tourist)).json()
    assert resp["mode"] == "template" and resp["text"] == run["explanation"]
    fake_ai.down.clear()
    fake_ai.explain_mode = "fallback"  # ИИ-сервис сам перешёл на шаблон
    resp = (await client.post(f"/api/recommendations/{run['run_id']}/explanation", headers=tourist)).json()
    assert resp["mode"] == "template"
    other = await client.post(
        "/api/auth/register", json={"email": "e@example.by", "password": "Secret123", "full_name": "Другой"}
    )
    foreign = await client.post(
        f"/api/recommendations/{run['run_id']}/explanation",
        headers={"Authorization": f"Bearer {other.json()['access_token']}"},
    )
    assert foreign.status_code == 404


async def _selection(client, tourist) -> tuple[int, int, dict]:
    pid = await make_profile(client, tourist)
    run = await make_run(client, tourist, pid)
    antalya = await city_id("Анталья")
    sel = await client.post("/api/selections", json={"run_id": run["run_id"], "city_id": antalya}, headers=tourist)
    assert sel.status_code == 201, sel.text
    return pid, sel.json()["id"], run


async def test_rating_and_apply(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    pid, sid, _ = await _selection(client, tourist)
    resp = await client.put(
        f"/api/selections/{sid}/rating",
        json={"rating": 5, "liked": ["beach"], "disliked": ["trip_cost"], "comment": "  Отлично  "},
        headers=tourist,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["profile_id"] == pid and body["warning"] is None
    assert (
        body["rating"]["rating"] == 5
        and body["rating"]["liked"] == ["beach"]
        and body["rating"]["comment"] == "Отлично"
    )
    sent = json.loads(next(r for r in fake_ai.requests if r.url.path == "/v1/profile/learn").content)
    assert sent["rating"] == 5 and sent["weights"]["beach"] == 5 and 0 <= sent["utilities"]["trip_cost"] <= 1
    suggestion = body["suggestion"]
    assert suggestion["weights_before"]["trip_cost"] == 5 and suggestion["weights_after"]["trip_cost"] < 5
    change = next(c for c in suggestion["changes"] if c["code"] == "trip_cost")
    assert change["name"] == "Стоимость поездки" and change["reason"] == "Вы отметили «не понравилось»"
    # Предложение не применяется само.
    assert (await client.get(f"/api/profiles/{pid}", headers=tourist)).json()["weights"]["trip_cost"] == 5

    applied = await client.post(
        f"/api/profiles/{pid}/apply-suggestion", json={"weights": suggestion["weights_after"]}, headers=tourist
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["weights"] == suggestion["weights_after"]
    versions = (await client.get(f"/api/profiles/{pid}/versions", headers=tourist)).json()
    assert versions[0]["reason"] == "learning" and "Стоимость поездки 5 →" in versions[0]["summary"]

    selection = (await client.get(f"/api/selections/{sid}", headers=tourist)).json()
    assert selection["rating"]["disliked"] == ["trip_cost"]
    # Повторная оценка заменяет предыдущую.
    await client.put(f"/api/selections/{sid}/rating", json={"rating": 2}, headers=tourist)
    async with get_session_factory()() as s:
        counts = (
            await s.execute(
                text(
                    "SELECT (SELECT count(*) FROM selection_ratings), (SELECT count(*) FROM selection_rating_criteria)"
                )
            )
        ).one()
    assert tuple(counts) == (1, 0)


async def test_rating_validation_and_ai_down(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    pid, sid, _ = await _selection(client, tourist)
    url = f"/api/selections/{sid}/rating"
    assert (await client.put(url, json={"rating": 6}, headers=tourist)).status_code == 422
    unknown = await client.put(url, json={"rating": 4, "liked": ["stars", "unicorns"]}, headers=tourist)
    assert unknown.json()["fields"] == {"liked": "Неизвестные критерии: stars, unicorns"}
    both = await client.put(url, json={"rating": 4, "liked": ["beach"], "disliked": ["beach"]}, headers=tourist)
    assert both.status_code == 422 and "disliked" in both.json()["fields"]
    fake_ai.down.add("/v1/profile/learn")
    down = (await client.put(url, json={"rating": 4}, headers=tourist)).json()
    assert down["suggestion"] is None and down["rating"]["rating"] == 4 and "оценка сохранена" in down["warning"]
    bad_apply = await client.post(
        f"/api/profiles/{pid}/apply-suggestion", json={"weights": {"beach": 9}}, headers=tourist
    )
    assert bad_apply.json()["fields"] == {"weights.beach": "Важность — целое число от 0 до 5"}
    unknown_apply = await client.post(
        f"/api/profiles/{pid}/apply-suggestion", json={"weights": {"stars": 3}}, headers=tourist
    )
    assert unknown_apply.json()["fields"] == {"weights.stars": "Неизвестный критерий"}
    other = await client.post(
        "/api/auth/register", json={"email": "r@example.by", "password": "Secret123", "full_name": "Другой"}
    )
    foreign = await client.put(
        url, json={"rating": 3}, headers={"Authorization": f"Bearer {other.json()['access_token']}"}
    )
    assert foreign.status_code == 404
