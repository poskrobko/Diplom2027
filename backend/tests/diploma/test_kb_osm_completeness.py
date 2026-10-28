"""Полнота базы знаний и поиск в OpenStreetMap с моком Nominatim (08 §9)."""

import time

import httpx
import pytest
from sqlalchemy import text

from app.db import get_session_factory
from app.features.osm_lookup.client import OSMClient
from app.features.osm_lookup.service import get_osm_client

NOMINATIM_ITEM = {
    "place_id": 1,
    "osm_type": "way",
    "osm_id": 123456,
    "lat": "36.8853",
    "lon": "30.6800",
    "category": "tourism",
    "type": "museum",
    "name": "Археологический музей Антальи",
    "display_name": "Археологический музей Антальи, Коньяалты, Анталья, Турция",
    "extratags": {"opening_hours": "Tu-Su 09:00-19:00", "website": "https://example.org"},
}


async def test_completeness(client: httpx.AsyncClient, expert: dict, tourist: dict, seeded) -> None:
    resp = await client.get("/api/kb/completeness", headers=expert)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    by_city = {c["city"]["name"]: c for c in body["cities"]}
    assert set(by_city) == {"Анталья", "Стамбул", "Барселона", "Прага", "Батуми"}
    antalya = {i["code"]: i["text"] for i in by_city["Анталья"]["issues"]}
    assert antalya["attractions_few"] == "Достопримечательностей 3 из 8 необходимых"
    assert antalya["coordinates_missing"] == "Нет координат у 6 объектов"
    assert antalya["embeddings_stale"] == "Векторы отсутствуют или устарели у 3 достопримечательностей"
    assert "climate_missing" not in antalya and "hotels_few" not in antalya and "scores_missing" not in antalya
    istanbul = {i["code"]: i["text"] for i in by_city["Стамбул"]["issues"]}
    assert istanbul["hotels_few"] == "Отелей 2 из 3 необходимых"
    assert istanbul["opening_hours_missing"] == "Нет часов работы у музеев: Музей Топкапы"
    assert by_city["Анталья"]["percent"] == round(100 * (8 - len(antalya)) / 8)
    summary = body["summary"]
    assert summary["cities"] == 5 and summary["complete"] == 0 and len(summary["checks"]) == 8
    assert next(c for c in summary["checks"] if c["code"] == "attractions_few")["failed"] == 5

    # Удаляем климат за 3 месяца — новая проблема.
    async with get_session_factory()() as s:
        await s.execute(
            text(
                "DELETE FROM city_climate WHERE month IN (1, 2, 3)"
                " AND city_id = (SELECT id FROM cities WHERE name = 'Прага')"
            )
        )
        await s.commit()
    prague = next(
        c
        for c in (await client.get("/api/kb/completeness", headers=expert)).json()["cities"]
        if c["city"]["name"] == "Прага"
    )
    assert {"code": "climate_missing", "text": "Нет климата за 3 месяца"} in prague["issues"]
    assert (await client.get("/api/kb/completeness", headers=tourist)).status_code == 403


def _osm_app(client: httpx.AsyncClient, osm: OSMClient) -> None:
    client._transport.app.dependency_overrides[get_osm_client] = lambda: osm  # type: ignore[attr-defined]


async def test_osm_search_with_mock(client: httpx.AsyncClient, expert: dict, tourist: dict, seeded) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[NOMINATIM_ITEM, {"lat": "x"}])

    osm = OSMClient(transport=httpx.MockTransport(handler), min_interval=0.0)
    _osm_app(client, osm)
    async with get_session_factory()() as s:
        antalya = (await s.execute(text("SELECT id FROM cities WHERE name = 'Анталья'"))).scalar_one()
    resp = await client.get(
        "/api/kb/osm/search", params={"q": "Археологический музей", "city_id": antalya}, headers=expert
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == [
        {
            "name": "Археологический музей Антальи",
            "display_name": "Археологический музей Антальи, Коньяалты, Анталья, Турция",
            "lat": 36.8853,
            "lon": 30.68,
            "osm_type": "way",
            "osm_id": 123456,
            "category": "museum",
            "osm_tag": "tourism=museum",
            "opening_hours": "Tu-Su 09:00-19:00",
            "website": "https://example.org",
        }
    ]
    request = seen[0]
    assert request.url.host == "nominatim.openstreetmap.org" and request.url.path == "/search"
    params = dict(request.url.params)
    assert params["q"] == "Археологический музей, Анталья" and params["format"] == "jsonv2"
    assert params["extratags"] == "1" and params["accept-language"] == "ru" and params["limit"] == "8"
    assert "viewbox" in params
    user_agent = next(v for k, v in request.headers.raw if k.lower() == b"user-agent")
    assert user_agent.decode("utf-8") == "TourPodbor/1.0 (учебный проект БГУИР)"

    # Повтор — из кэша, без обращения к Nominatim.
    await client.get("/api/kb/osm/search", params={"q": "Археологический музей", "city_id": antalya}, headers=expert)
    assert osm.requests == 1 and len(seen) == 1
    assert (await client.get("/api/kb/osm/search", params={"q": "музей"}, headers=tourist)).status_code == 403
    assert (
        await client.get("/api/kb/osm/search", params={"q": "музей", "city_id": 999999}, headers=expert)
    ).status_code == 404
    await osm.aclose()


async def test_osm_rate_limit() -> None:
    stamps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        stamps.append(time.monotonic())
        return httpx.Response(200, json=[])

    osm = OSMClient(transport=httpx.MockTransport(handler), min_interval=0.3)
    await osm.search("первый")
    await osm.search("второй")
    await osm.search("третий")
    assert len(stamps) == 3 and stamps[1] - stamps[0] >= 0.29 and stamps[2] - stamps[1] >= 0.29
    await osm.aclose()


@pytest.mark.parametrize("failure", ["connect", "status"])
async def test_osm_unavailable(client: httpx.AsyncClient, expert: dict, failure: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if failure == "connect":
            raise httpx.ConnectError("нет сети", request=request)
        return httpx.Response(429, text="Too Many Requests")

    osm = OSMClient(transport=httpx.MockTransport(handler), min_interval=0.0)
    _osm_app(client, osm)
    resp = await client.get("/api/kb/osm/search", params={"q": "Колизей"}, headers=expert)
    assert resp.status_code == 503
    assert resp.json() == {"detail": "Нет доступа к OpenStreetMap", "code": "osm_unavailable", "fields": None}
    await osm.aclose()
