"""Полный сценарий подбора с фейковым ИИ-сервисом: уровень 1, уровень 2, подборка, история."""

import httpx
import pytest
from sqlalchemy import select, text

from app.db import get_session_factory
from app.models import AICallLog
from tests.conftest import profile_payload
from tests.fake_ai import FakeAIService


async def _profile(client: httpx.AsyncClient, headers: dict, **overrides) -> int:
    resp = await client.post("/api/profiles", json=profile_payload(**overrides), headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def test_full_scenario(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    profile_id = await _profile(client, tourist)
    resp = await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)
    assert resp.status_code == 201, resp.text
    run = resp.json()

    assert run["method"] == "topsis" and run["method_name"] == "TOPSIS" and run["explanation_mode"] == "template"
    # Барселона и Прага исключены по визе (visa_free_only), остальные — кандидаты.
    excluded = {e["city"]["name"]: (e["reason_code"], e["reason_text"]) for e in run["excluded"]}
    assert excluded == {
        "Барселона": ("visa", "Требуется оформление визы"),
        "Прага": ("visa", "Требуется оформление визы"),
    }
    names = [r["city"]["name"] for r in run["results"]]
    assert sorted(names) == ["Анталья", "Батуми", "Стамбул"]
    assert [r["rank"] for r in run["results"]] == [1, 2, 3]
    scores = [r["score"] for r in run["results"]]
    assert scores == sorted(scores, reverse=True) and all(0 <= s <= 1 for s in scores)

    # Веса нормализованы по критериям с весом > 0 (nightlife = 0 не участвует).
    codes = [c["code"] for c in run["criteria"]]
    assert "nightlife" not in codes and codes[0] == "trip_cost"
    assert sum(c["weight"] for c in run["criteria"]) == pytest.approx(1, abs=1e-3)
    assert run["criteria"][0]["weight"] == pytest.approx(5 / 37, abs=1e-4)

    by_city = {r["city"]["name"]: {v["criterion_code"]: v for v in r["values"]} for r in run["results"]}
    antalya = by_city["Анталья"]
    # Стоимость: 420 × 2,75 + медиана(60, 90, 150) × 7 × 2 + 45 × 8 × 2,5 = 3315.
    assert antalya["trip_cost"]["raw_value"] == 3315 and antalya["trip_cost"]["display_value"] == "3 315 \ue000"
    # Июль: 28 °C при «тепло» (21…27) → 9; осадки 5 мм → штраф 0,1.
    assert antalya["climate_comfort"]["raw_value"] == 8.9
    assert antalya["beach"]["raw_value"] == 9  # море 27 °C → k = 1
    assert by_city["Стамбул"]["trip_cost"]["raw_value"] == 3603
    assert by_city["Батуми"]["beach"]["raw_value"] == 7 and by_city["Батуми"]["flight_time"]["display_value"] == "3 ч"
    assert all(0 <= v["raw_value"] <= 10 for v in antalya.values() if v["criterion_code"] == "interests_match")
    for result in run["results"]:
        assert len(result["strengths"]) <= 3 and len(result["weaknesses"]) <= 3
    best = run["results"][0]["city"]["name"]
    assert run["explanation"].startswith(f"Лучше всего вашим предпочтениям соответствует {best}")
    assert run["warnings"] == []
    assert run["profile"]["id"] == profile_id and run["profile"]["constraints"]["month"] == 7

    # Повтор ответа из БД совпадает с исходным.
    replay = await client.get(f"/api/recommendations/{run['run_id']}", headers=tourist)
    assert replay.json() == run

    history = (await client.get("/api/recommendations", headers=tourist)).json()
    assert history["total"] == 1 and history["items"][0]["top_city"]["name"] == best
    assert history["items"][0]["profile_name"] == "Отпуск летом"

    # Уровень 2 — внутри города.
    antalya_id = next(r["city"]["id"] for r in run["results"] if r["city"]["name"] == "Анталья")
    level2 = await client.post(f"/api/recommendations/{run['run_id']}/cities/{antalya_id}", headers=tourist)
    assert level2.status_code == 200, level2.text
    city = level2.json()
    assert city["city"]["name"] == "Анталья"
    assert len(city["hotels"]) == 3 and [h["rank"] for h in city["hotels"]] == [1, 2, 3]
    assert [c["code"] for c in city["hotel_criteria"]] == [
        "price_per_night",
        "stars",
        "rating",
        "distance_center",
        "amenities_match",
    ]
    lara = next(h for h in city["hotels"] if h["hotel"]["name"] == "Лара Бич Резорт")
    am = next(v for v in lara["values"] if v["criterion_code"] == "amenities_match")
    assert am["raw_value"] == 1.0 and am["display_value"] == "100 %"
    assert city["estimated_cost"] == {"flight": 1155, "lodging": 1260, "daily": 900, "total": 3315}
    attractions = city["attractions"]
    assert len(attractions) == 3 and attractions[0]["score"] >= attractions[-1]["score"]
    beach = next(a for a in attractions if a["attraction"]["name"] == "Пляж Лара")
    assert beach["category_match"] is True and beach["similarity"] is not None
    expected = round(0.6 * beach["similarity"] + 0.25 + 0.15 * 0.9, 4)
    assert beach["score"] == pytest.approx(expected, abs=1e-4)

    # Город вне результатов запуска — 404.
    prague_id = next(e["city"]["id"] for e in run["excluded"] if e["city"]["name"] == "Прага")
    assert (
        await client.post(f"/api/recommendations/{run['run_id']}/cities/{prague_id}", headers=tourist)
    ).status_code == 404

    # Подборка.
    hotel_id = city["hotels"][0]["hotel"]["id"]
    attraction_ids = [a["attraction"]["id"] for a in attractions[:2]]
    sel = await client.post(
        "/api/selections",
        headers=tourist,
        json={"run_id": run["run_id"], "city_id": antalya_id, "hotel_id": hotel_id, "attraction_ids": attraction_ids},
    )
    assert sel.status_code == 201, sel.text
    selection = sel.json()
    assert selection["title"] == "Анталья, июль — 7 ночей"
    assert selection["travelers"] == 3 and selection["month"] == 7 and selection["hotel"]["id"] == hotel_id
    assert selection["hotel_score"] == city["hotels"][0]["score"]
    assert [a["position"] for a in selection["attractions"]] == [1, 2]
    assert selection["attractions"][0]["match_score"] == attractions[0]["score"]
    assert "Анталья (Турция)" in selection["explanation"] and "Оценочная стоимость поездки" in selection["explanation"]
    hotel_price = city["hotels"][0]["hotel"]["price_per_night_byn"]
    assert selection["estimated_cost"]["lodging"] == round(hotel_price * 7 * 2)

    listed = (await client.get("/api/selections", headers=tourist)).json()
    assert listed["total"] == 1 and listed["items"][0]["hotel_name"] == city["hotels"][0]["hotel"]["name"]
    got = (await client.get(f"/api/selections/{selection['id']}", headers=tourist)).json()
    assert got == selection

    foreign = await client.post(
        "/api/selections",
        headers=tourist,
        json={"run_id": run["run_id"], "city_id": antalya_id, "hotel_id": hotel_id, "attraction_ids": [999999]},
    )
    assert foreign.status_code == 422 and "attraction_ids" in foreign.json()["fields"]
    assert (await client.delete(f"/api/selections/{selection['id']}", headers=tourist)).status_code == 204
    assert (await client.get(f"/api/selections/{selection['id']}", headers=tourist)).status_code == 404

    async with get_session_factory()() as s:
        ops = {e.operation for e in (await s.scalars(select(AICallLog))).all()}
    assert {"rank", "interest_match", "attraction_match"} <= ops


async def test_zero_candidates(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    profile_id = await _profile(client, tourist, constraints={"budget_byn": 300, "visa_free_only": False})
    resp = await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)
    assert resp.status_code == 200
    body = resp.json()
    assert body["results"] == [] and len(body["excluded"]) == 5
    assert {e["reason_code"] for e in body["excluded"]} == {"budget", "flight"}
    assert body["explanation"].startswith("Ни один город не удовлетворяет заданным ограничениям")
    assert body["criteria"]  # веса профиля всё равно показаны
    assert "/v1/rank" not in fake_ai.calls


async def test_single_candidate_no_ranking(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    profile_id = await _profile(client, tourist, constraints={"max_flight_hours": 2.5})
    body = (await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)).json()
    assert [r["city"]["name"] for r in body["results"]] == ["Стамбул"]
    assert body["results"][0]["score"] == 1 and body["results"][0]["rank"] == 1
    assert "/v1/rank" not in fake_ai.calls
    assert "только один город" in body["explanation"]
    reasons = {e["city"]["name"]: e["reason_text"] for e in body["excluded"]}
    assert reasons["Анталья"] == "Перелёт дольше 2,5 ч"


async def test_rank_unavailable_returns_503(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    profile_id = await _profile(client, tourist)
    fake_ai.down.add("/v1/rank")
    resp = await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)
    assert resp.status_code == 503 and resp.json()["code"] == "ai_unavailable"
    async with get_session_factory()() as s:
        assert (await s.execute(text("SELECT count(*) FROM recommendation_runs"))).scalar_one() == 0
        errors = (await s.scalars(select(AICallLog).where(AICallLog.status == "error"))).all()
    assert [e.operation for e in errors] == ["rank"]


async def test_interests_fallback_to_categories(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    profile_id = await _profile(client, tourist)
    fake_ai.down.add("/v1/match/groups")
    body = (await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)).json()
    assert any("по выбранным категориям" in w for w in body["warnings"])
    values = {
        r["city"]["name"]: next(v["raw_value"] for v in r["values"] if v["criterion_code"] == "interests_match")
        for r in body["results"]
    }
    # Анталья: beach, family, history — все 3 в категориях интересов → 10; Стамбул: ни одной → 0.
    assert values["Анталья"] == 10 and values["Стамбул"] == 0
    assert values["Батуми"] == pytest.approx(10 / 3, abs=1e-3)


async def test_interests_dropped_and_embeddings_fallback(
    client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    profile_id = await _profile(client, tourist, interests_text="", interest_categories=[])
    body = (await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)).json()
    assert "interests_match" not in [c["code"] for c in body["criteria"]]
    assert body["warnings"] == ["Интересы не указаны — критерий «Соответствие интересам» не учитывается"]

    await client.delete(f"/api/profiles/{profile_id}", headers=tourist)
    profile_id = await _profile(client, tourist)
    fake_ai.embeddings_mode = "fallback"
    body = (await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)).json()
    assert any("по совпадению ключевых слов" in w for w in body["warnings"])
    # Сохранённый запуск сохраняет предупреждения.
    replay = (await client.get(f"/api/recommendations/{body['run_id']}", headers=tourist)).json()
    assert replay["warnings"] == body["warnings"]


async def test_run_belongs_to_owner(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    from tests.conftest import make_user

    profile_id = await _profile(client, tourist)
    run = (await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=tourist)).json()
    other = await make_user(client, "other@example.by")
    assert (await client.get(f"/api/recommendations/{run['run_id']}", headers=other)).status_code == 404
    assert (
        await client.post("/api/recommendations", json={"profile_id": profile_id}, headers=other)
    ).status_code == 404
