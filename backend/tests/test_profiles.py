"""Профили: валидация, лимит в курсовой, владение, разбор свободного текста."""

from datetime import date

import httpx
from sqlalchemy import select

from app.db import get_session_factory
from app.models import AICallLog
from app.services.profile_parsing import complete_draft
from tests.conftest import make_user, profile_payload
from tests.fake_ai import FakeAIService


async def test_profile_crud_and_limit(client: httpx.AsyncClient, tourist: dict) -> None:
    created = await client.post("/api/profiles", json=profile_payload(), headers=tourist)
    assert created.status_code == 201, created.text
    profile = created.json()
    assert profile["weights"]["beach"] == 5 and profile["weights"]["nightlife"] == 0
    assert profile["hotel"]["amenities"] == ["breakfast", "family_rooms", "pool"]
    assert profile["interests_text"] == "тёплое море, пляж, аквапарк для детей"

    second = await client.post("/api/profiles", json=profile_payload(name="Второй"), headers=tourist)
    assert second.status_code == 409
    assert second.json() == {"detail": "В этой версии доступен один профиль", "code": "profile_limit", "fields": None}

    listed = (await client.get("/api/profiles", headers=tourist)).json()
    assert [p["name"] for p in listed] == ["Отпуск летом"] and listed[0]["month"] == 7

    updated = await client.put(
        f"/api/profiles/{profile['id']}",
        headers=tourist,
        json=profile_payload(
            name="Осень",
            constraints={"month": 10, "budget_usd": None},
            interest_categories=["museum"],
            hotel={"weights": {"stars": 5}, "min_stars": None, "amenities": []},
        ),
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["name"] == "Осень" and body["constraints"]["month"] == 10 and body["constraints"]["budget_usd"] is None
    assert body["interest_categories"] == ["museum"] and body["hotel"]["weights"]["price_per_night"] == 0

    assert (await client.delete(f"/api/profiles/{profile['id']}", headers=tourist)).status_code == 204
    assert (await client.get(f"/api/profiles/{profile['id']}", headers=tourist)).status_code == 404
    assert (await client.post("/api/profiles", json=profile_payload(), headers=tourist)).status_code == 201


async def test_profile_belongs_to_owner(client: httpx.AsyncClient, tourist: dict) -> None:
    profile = (await client.post("/api/profiles", json=profile_payload(), headers=tourist)).json()
    other = await make_user(client, "other@example.by")
    assert (await client.get(f"/api/profiles/{profile['id']}", headers=other)).status_code == 404
    assert (await client.delete(f"/api/profiles/{profile['id']}", headers=other)).status_code == 404


async def test_profile_validation_messages(client: httpx.AsyncClient, tourist: dict) -> None:
    bad = profile_payload(
        constraints={
            "month": 13,
            "nights": 0,
            "adults": 1,
            "children": 11,
            "budget_usd": 50,
            "max_flight_hours": 30,
            "preferred_climate": "arctic",
        },
        weights={"beach": 7, "spaceflight": 3},
        interest_categories=["beach", "unknown"],
        hotel={"weights": {"stars": 0}, "min_stars": 6, "amenities": ["helipad"]},
    )
    resp = await client.post("/api/profiles", json=bad, headers=tourist)
    assert resp.status_code == 422
    fields = resp.json()["fields"]
    assert fields["constraints.month"] == "Значение должно быть не больше 12"
    assert fields["constraints.nights"] == "Значение должно быть не меньше 1"
    assert fields["constraints.children"] == "Значение должно быть не больше 10"
    assert fields["constraints.budget_usd"] == "Значение должно быть не меньше 100"
    assert fields["constraints.max_flight_hours"] == "Значение должно быть не больше 24"
    assert fields["constraints.preferred_climate"] == "Недопустимое значение"
    assert fields["weights.beach"] == "Значение должно быть не больше 5"
    assert fields["weights.spaceflight"] == "Неизвестное поле"
    assert fields["interest_categories.1"] == "Недопустимое значение"
    assert fields["hotel.min_stars"] == "Значение должно быть не больше 5"
    assert fields["hotel.amenities.0"] == "Недопустимое значение"

    zero = profile_payload(weights=dict.fromkeys(profile_payload()["weights"], 0))
    resp = await client.post("/api/profiles", json=zero, headers=tourist)
    assert resp.json()["fields"]["weights"] == "Укажите важность хотя бы одного критерия (больше 0)"

    missing_month = profile_payload()
    del missing_month["constraints"]["month"]
    resp = await client.post("/api/profiles", json=missing_month, headers=tourist)
    assert resp.json()["fields"] == {"constraints.month": "Обязательное поле"}

    unknown_country = profile_payload(constraints={"excluded_country_ids": [999]})
    resp = await client.post("/api/profiles", json=unknown_country, headers=tourist)
    assert resp.status_code == 422 and "constraints.excluded_country_ids" in resp.json()["fields"]


async def test_parse_text(client: httpx.AsyncClient, tourist: dict, fake_ai: FakeAIService) -> None:
    short = await client.post("/api/profiles/parse-text", json={"text": "море"}, headers=tourist)
    assert short.status_code == 422

    resp = await client.post(
        "/api/profiles/parse-text",
        headers=tourist,
        json={"text": "Хочу в мае на море с ребёнком, до 2000 долларов, без визы"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    draft = body["draft"]
    assert body["mode"] == "llm" and body["warning"] is None
    assert draft["source"] == "text"
    assert draft["constraints"] == {
        "month": 5,
        "nights": 7,
        "adults": 2,
        "children": 1,
        "budget_usd": 2000.0,
        "visa_free_only": True,
        "max_flight_hours": None,
        "preferred_climate": "warm",
        "excluded_country_ids": [],
    }
    # Нераспознанные веса — по умолчанию 3; неизвестные коды отброшены.
    assert draft["weights"]["beach"] == 5 and draft["weights"]["culture"] == 3
    assert draft["hotel"]["weights"] == dict.fromkeys(draft["hotel"]["weights"], 3)
    assert draft["interest_categories"] == ["beach", "family"] and draft["hotel"]["amenities"] == ["pool"]
    assert "constraints.month" in body["recognized"] and "interest_categories" in body["recognized"]
    assert "«в мае» → месяц 5" in body["notes"]

    # Черновик не сохраняется.
    assert (await client.get("/api/profiles", headers=tourist)).json() == []
    async with get_session_factory()() as s:
        log = (await s.scalars(select(AICallLog))).all()
    assert [(e.operation, e.status, e.provider) for e in log] == [("parse_profile", "ok", "fake")]


async def test_parse_text_fallback_and_unavailable(
    client: httpx.AsyncClient, tourist: dict, fake_ai: FakeAIService
) -> None:
    fake_ai.parse_response = {
        "draft": {"constraints": {}},
        "recognized": [],
        "notes": [],
        "meta": {"mode": "fallback", "provider": "keywords"},
    }
    resp = await client.post(
        "/api/profiles/parse-text", json={"text": "Просто хочу отдохнуть где-нибудь"}, headers=tourist
    )
    body = resp.json()
    assert body["mode"] == "fallback"
    assert body["warning"] == "Языковая модель недоступна, использован упрощённый разбор по ключевым словам"
    assert any(n.startswith("Месяц не указан") for n in body["notes"])

    fake_ai.down.add("all")
    resp = await client.post(
        "/api/profiles/parse-text", json={"text": "Просто хочу отдохнуть где-нибудь"}, headers=tourist
    )
    assert resp.status_code == 503 and resp.json()["code"] == "ai_unavailable"
    async with get_session_factory()() as s:
        statuses = [e.status for e in (await s.scalars(select(AICallLog).order_by(AICallLog.id))).all()]
    assert statuses == ["fallback", "error"]


def test_complete_draft_clips_values() -> None:
    draft, recognized, notes = complete_draft(
        {"constraints": {"month": 12, "nights": 99, "adults": 0, "budget_usd": 10}, "weights": {"beach": 9}},
        date(2026, 10, 27),
    )
    assert draft.constraints.month == 12 and draft.constraints.nights == 7 and draft.constraints.adults == 2
    assert draft.constraints.budget_usd is None and "Бюджет не указан" in notes
    assert draft.city_weights()["beach"] == 3 and recognized == {"constraints.month"}
    draft, _, notes = complete_draft({}, date(2026, 12, 5))
    assert draft.constraints.month == 1 and notes[0].startswith("Месяц не указан — подставлен январь")
