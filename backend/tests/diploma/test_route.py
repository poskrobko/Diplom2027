"""Маршрут по дням и маршрут в подборке (контракт 08 §4)."""

import json
from datetime import date

import httpx
from sqlalchemy import text

from app.db import get_session_factory
from app.features.route.service import default_date_from
from tests.diploma.conftest import city_id, make_profile, make_run
from tests.fake_ai import FakeAIService


def test_default_date_from() -> None:
    today = date(2026, 10, 28)
    assert default_date_from(7, today) == date(2027, 7, 1)
    assert default_date_from(12, today) == date(2026, 12, 1)
    assert default_date_from(10, today) == today


async def _setup(client, tourist):
    run = await make_run(client, tourist, await make_profile(client, tourist))
    antalya = await city_id("Анталья")
    async with get_session_factory()() as s:
        hotel = (await s.execute(text("SELECT id FROM hotels WHERE name = 'Лара Бич Резорт'"))).scalar_one()
        attractions = dict((await s.execute(text("SELECT name, id FROM attractions"))).all())
    return run, antalya, hotel, attractions


async def test_route_candidates(client: httpx.AsyncClient, tourist: dict, geo, fake_ai: FakeAIService) -> None:
    run, antalya, hotel, attractions = await _setup(client, tourist)
    url = f"/api/recommendations/{run['run_id']}/cities/{antalya}/route"
    resp = await client.post(
        url, json={"hotel_id": hotel, "attraction_ids": None, "date_from": "2027-07-01"}, headers=tourist
    )
    assert resp.status_code == 200, resp.text
    route = resp.json()
    assert route["hotel"]["name"] == "Лара Бич Резорт" and route["start"]["lat"] == 36.86
    assert route["days_count"] == 7 and len(route["days"]) == 7 and route["days"][0]["date"] == "2027-07-01"
    scheduled = {i["name"] for d in route["days"] for i in d["items"]}
    assert scheduled == {"Пляж Лара", "Аквапарк Аквалэнд"}
    item = next(i for d in route["days"] for i in d["items"])
    assert {"id", "name", "lat", "lon", "arrive", "depart", "travel_min", "category"} <= set(item)
    assert route["unscheduled"] == [
        {
            "id": attractions["Ворота Адриана"],
            "name": "Ворота Адриана",
            "lat": None,
            "lon": None,
            "reason": "no_coordinates",
            "reason_text": "Нет координат",
        }
    ]
    sent = json.loads(next(r for r in fake_ai.requests if r.url.path == "/v1/route").content)
    assert sent["start"] == {"lat": 36.86, "lon": 30.79} and sent["days"] == 7 and sent["speed_kmh"] == 12
    assert {i["id"] for i in sent["items"]} == {attractions["Пляж Лара"], attractions["Аквапарк Аквалэнд"]}


async def test_route_explicit_and_closed(client: httpx.AsyncClient, tourist: dict, geo, fake_ai: FakeAIService) -> None:
    run, antalya, _, attractions = await _setup(client, tourist)
    async with get_session_factory()() as s:
        await s.execute(text("UPDATE attractions SET opening_hours = 'off' WHERE name = 'Аквапарк Аквалэнд'"))
        await s.commit()
    url = f"/api/recommendations/{run['run_id']}/cities/{antalya}/route"
    resp = await client.post(
        url, json={"attraction_ids": [attractions["Аквапарк Аквалэнд"], attractions["Пляж Лара"]]}, headers=tourist
    )
    route = resp.json()
    assert route["hotel"] is None and route["start"]["name"] == "Центр города Анталья"
    assert [u["reason"] for u in route["unscheduled"]] == ["closed"]
    assert route["unscheduled"][0]["reason_text"] == "Закрыто в дни поездки"
    foreign = await client.post(url, json={"attraction_ids": [attractions["Карлов мост"]]}, headers=tourist)
    assert foreign.status_code == 422 and "attraction_ids" in foreign.json()["fields"]
    bad_hotel = await client.post(url, json={"hotel_id": 999999}, headers=tourist)
    assert bad_hotel.status_code == 422
    prague = await city_id("Прага")  # исключена из запуска
    assert (
        await client.post(f"/api/recommendations/{run['run_id']}/cities/{prague}/route", headers=tourist)
    ).status_code == 404
    fake_ai.down.add("/v1/route")
    down = await client.post(url, json={}, headers=tourist)
    assert down.status_code == 503 and down.json()["code"] == "ai_unavailable"


async def test_selection_with_route(client: httpx.AsyncClient, tourist: dict, geo) -> None:
    run, antalya, hotel, attractions = await _setup(client, tourist)
    route = (
        await client.post(
            f"/api/recommendations/{run['run_id']}/cities/{antalya}/route", json={"hotel_id": hotel}, headers=tourist
        )
    ).json()
    resp = await client.post(
        "/api/selections",
        json={
            "run_id": run["run_id"],
            "city_id": antalya,
            "hotel_id": hotel,
            "attraction_ids": [attractions["Пляж Лара"]],
            "route": route,
        },
        headers=tourist,
    )
    assert resp.status_code == 201, resp.text
    selection = resp.json()
    saved = selection["route"]
    original = [
        (d["day"], [(i["id"], i["arrive"], i["depart"]) for i in d["items"]]) for d in route["days"] if d["items"]
    ]
    assert [(d["day"], [(i["id"], i["arrive"], i["depart"]) for i in d["items"]]) for d in saved["days"]] == original
    assert saved["days"][0]["items"][0]["name"] and saved["days"][0]["items"][0]["lat"] is not None
    assert selection["rating"] is None
    got = (await client.get(f"/api/selections/{selection['id']}", headers=tourist)).json()
    assert got == selection
    async with get_session_factory()() as s:
        n = (await s.execute(text("SELECT count(*) FROM selection_route_items"))).scalar_one()
    assert n == sum(len(d["items"]) for d in route["days"])

    plain = await client.post("/api/selections", json={"run_id": run["run_id"], "city_id": antalya}, headers=tourist)
    assert plain.status_code == 201 and plain.json()["route"] is None

    bad = await client.post(
        "/api/selections",
        json={
            "run_id": run["run_id"],
            "city_id": antalya,
            "route": {
                "days": [
                    {"day": 1, "items": [{"id": attractions["Карлов мост"], "arrive": "10:00", "depart": "11:00"}]}
                ]
            },
        },
        headers=tourist,
    )
    assert bad.status_code == 422 and "route" in bad.json()["fields"]
    malformed = await client.post(
        "/api/selections",
        json={"run_id": run["run_id"], "city_id": antalya, "route": {"days": [{"day": 20, "items": []}]}},
        headers=tourist,
    )
    assert malformed.status_code == 422 and "route.days.0.day" in malformed.json()["fields"]
    async with get_session_factory()() as s:
        count = (await s.execute(text("SELECT count(*) FROM selections"))).scalar_one()
    assert count == 2  # ошибочные подборки не сохранены
