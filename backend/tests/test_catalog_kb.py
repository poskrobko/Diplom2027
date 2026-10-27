"""Каталог (публичный просмотр) и база знаний (права, CRUD, архив, климат, оценки, векторы)."""

import httpx
from sqlalchemy import select

from app.db import get_session_factory
from app.models import AttractionEmbedding
from tests.fake_ai import FakeAIService

CITY = {
    "country_id": 0,
    "name": "Измир",
    "latitude": 38.42,
    "longitude": 27.14,
    "description": "Город на Эгейском море.",
    "avg_daily_cost_usd": 50,
    "flight_price_usd": 450,
    "flight_hours": 4,
}


async def _country_id(client: httpx.AsyncClient, iso: str) -> int:
    countries = (await client.get("/api/catalog/countries")).json()
    return next(c["id"] for c in countries if c["iso_code"] == iso)


async def test_catalog_browse(client: httpx.AsyncClient, seeded) -> None:
    countries = (await client.get("/api/catalog/countries")).json()
    assert [c["name"] for c in countries] == ["Грузия", "Испания", "Турция", "Чехия"]
    turkey = next(c for c in countries if c["iso_code"] == "TR")
    assert turkey["cities_count"] == 2 and turkey["visa_regime_label"] == "Без визы"

    detail = (await client.get(f"/api/catalog/countries/{turkey['id']}")).json()
    assert detail["currency_code"] == "TRY" and {c["name"] for c in detail["cities"]} == {"Анталья", "Стамбул"}

    page = (await client.get("/api/catalog/cities", params={"page_size": 2})).json()
    assert page["total"] == 5 and len(page["items"]) == 2 and page["page"] == 1
    found = (await client.get("/api/catalog/cities", params={"search": "анта"})).json()
    assert [c["name"] for c in found["items"]] == ["Анталья"]

    city = (await client.get(f"/api/catalog/cities/{found['items'][0]['id']}")).json()
    assert city["country"]["visa_regime_label"] == "Без визы" and len(city["climate"]) == 12
    assert {s["criterion_code"] for s in city["scores"]} >= {"beach", "culture"}
    assert len(city["hotels"]) == 3 and len(city["attractions"]) == 3
    hotel = city["hotels"][0]
    assert (await client.get(f"/api/catalog/hotels/{hotel['id']}")).json()["amenities"]
    attraction = city["attractions"][0]
    assert (await client.get(f"/api/catalog/attractions/{attraction['id']}")).json()["category"]["code"]
    assert (await client.get("/api/catalog/cities/999999")).json()["detail"] == "Город не найден"


async def test_kb_forbidden_for_tourist_and_guest(client: httpx.AsyncClient, tourist: dict) -> None:
    for method, url in (
        ("get", "/api/kb/countries"),
        ("post", "/api/kb/countries"),
        ("post", "/api/kb/embeddings/rebuild"),
        ("get", "/api/kb/embeddings/status"),
    ):
        resp = await client.request(method, url, headers=tourist, json={})
        assert resp.status_code == 403, url
        assert (await client.request(method, url, json={})).status_code == 401


async def test_kb_country_city_crud_and_archive(client: httpx.AsyncClient, expert: dict, seeded) -> None:
    resp = await client.post(
        "/api/kb/countries",
        headers=expert,
        json={"name": "Кипр", "iso_code": "cy", "visa_regime": "evisa", "currency_code": "eur"},
    )
    assert resp.status_code == 201 and resp.json()["iso_code"] == "CY" and resp.json()["currency_code"] == "EUR"
    cyprus = resp.json()["id"]
    dup = await client.post(
        "/api/kb/countries",
        headers=expert,
        json={"name": "Кипр", "iso_code": "CX", "visa_regime": "none", "currency_code": "EUR"},
    )
    assert dup.status_code == 409 and dup.json()["fields"] == {"name": "Значение уже используется"}

    turkey = await _country_id(client, "TR")
    city = await client.post("/api/kb/cities", headers=expert, json={**CITY, "country_id": turkey})
    assert city.status_code == 201 and city.json()["is_archived"] is False
    city_id = city.json()["id"]
    bad_country = await client.post("/api/kb/cities", headers=expert, json={**CITY, "country_id": 999})
    assert bad_country.status_code == 422 and bad_country.json()["fields"] == {"country_id": "Страна не найдена"}

    upd = await client.put(
        f"/api/kb/cities/{city_id}", headers=expert, json={**CITY, "country_id": turkey, "flight_hours": 3.5}
    )
    assert upd.json()["flight_hours"] == 3.5

    # Архивирование скрывает город из каталога, но не из базы знаний.
    assert (await client.post(f"/api/kb/cities/{city_id}/archive", headers=expert)).status_code == 204
    assert (await client.get(f"/api/catalog/cities/{city_id}")).status_code == 404
    kb_list = (await client.get("/api/kb/cities", headers=expert, params={"include_archived": True})).json()
    assert any(c["id"] == city_id and c["is_archived"] for c in kb_list["items"])
    assert all(c["id"] != city_id for c in (await client.get("/api/kb/cities", headers=expert)).json()["items"])
    assert (await client.post(f"/api/kb/cities/{city_id}/restore", headers=expert)).status_code == 204
    assert (await client.get(f"/api/catalog/cities/{city_id}")).status_code == 200

    assert (await client.post(f"/api/kb/countries/{cyprus}/archive", headers=expert)).status_code == 204
    names = [c["name"] for c in (await client.get("/api/catalog/countries")).json()]
    assert "Кипр" not in names
    with_archived = (await client.get("/api/kb/countries", headers=expert, params={"include_archived": True})).json()
    assert any(c["name"] == "Кипр" and c["is_archived"] for c in with_archived)


async def test_kb_climate_and_scores(client: httpx.AsyncClient, expert: dict, seeded) -> None:
    cities = (await client.get("/api/kb/cities", headers=expert, params={"search": "Прага"})).json()["items"]
    city_id = cities[0]["id"]
    eleven = [{"month": m, "avg_temp_c": 10, "precipitation_mm": 20, "sea_temp_c": None} for m in range(1, 12)]
    resp = await client.put(f"/api/kb/cities/{city_id}/climate", headers=expert, json=eleven)
    assert resp.status_code == 422 and "ровно за 12 месяцев" in resp.json()["fields"]["body"]
    twelve = [*eleven, {"month": 12, "avg_temp_c": -2, "precipitation_mm": 30, "sea_temp_c": None}]
    assert (await client.put(f"/api/kb/cities/{city_id}/climate", headers=expert, json=twelve)).status_code == 204
    detail = (await client.get(f"/api/kb/cities/{city_id}", headers=expert)).json()
    assert detail["climate"][11]["avg_temp_c"] == -2 and detail["climate"][0]["avg_temp_c"] == 10

    bad = await client.put(
        f"/api/kb/cities/{city_id}/scores", headers=expert, json=[{"criterion_code": "trip_cost", "value": 5}]
    )
    assert bad.status_code == 422 and bad.json()["fields"] == {"0.criterion_code": "Критерий не оценивается экспертом"}
    ok = await client.put(
        f"/api/kb/cities/{city_id}/scores",
        headers=expert,
        json=[{"criterion_code": "culture", "value": 7.5}, {"criterion_code": "beach", "value": 1}],
    )
    assert ok.status_code == 204
    scores = {
        s["criterion_code"]: s["value"]
        for s in (await client.get(f"/api/kb/cities/{city_id}", headers=expert)).json()["scores"]
    }
    assert scores["culture"] == 7.5 and scores["beach"] == 1


async def test_kb_hotels_and_attractions(
    client: httpx.AsyncClient, expert: dict, seeded, fake_ai: FakeAIService
) -> None:
    city_id = (await client.get("/api/kb/cities", headers=expert, params={"search": "Батуми"})).json()["items"][0]["id"]
    hotel = await client.post(
        "/api/kb/hotels",
        headers=expert,
        json={
            "city_id": city_id,
            "name": "Новый отель",
            "stars": 4,
            "rating": 8.8,
            "price_per_night_usd": 95,
            "distance_center_km": 1.2,
            "amenity_codes": ["wifi", "pool"],
        },
    )
    assert hotel.status_code == 201 and hotel.json()["is_demo"] is False
    assert [a["code"] for a in hotel.json()["amenities"]] == ["wifi", "pool"]
    bad = await client.post(
        "/api/kb/hotels",
        headers=expert,
        json={
            "city_id": city_id,
            "name": "Ещё",
            "stars": 4,
            "rating": 8,
            "price_per_night_usd": 95,
            "distance_center_km": 1,
            "amenity_codes": ["helipad"],
        },
    )
    assert bad.status_code == 422 and "helipad" in bad.json()["fields"]["amenity_codes"]
    hid = hotel.json()["id"]
    assert (await client.post(f"/api/kb/hotels/{hid}/archive", headers=expert)).status_code == 204
    assert (await client.get(f"/api/catalog/hotels/{hid}")).status_code == 404

    # Создание достопримечательности запускает фоновый расчёт вектора.
    attraction = await client.post(
        "/api/kb/attractions",
        headers=expert,
        json={
            "city_id": city_id,
            "category_code": "museum",
            "name": "Музей Батуми",
            "description": "Краеведческий музей с историей Аджарии.",
            "visit_duration_min": 60,
        },
    )
    assert attraction.status_code == 201, attraction.text
    aid = attraction.json()["id"]
    assert "/v1/embed" in fake_ai.calls
    status = (await client.get("/api/kb/embeddings/status", headers=expert)).json()
    assert status == {"total": 16, "up_to_date": 1, "stale": 0, "missing": 15, "model": "bge-m3"}

    # Изменение текста делает вектор устаревшим (фоновый пересчёт отключим, чтобы это увидеть).
    fake_ai.down.add("/v1/embed")
    upd = await client.put(
        f"/api/kb/attractions/{aid}",
        headers=expert,
        json={
            "city_id": city_id,
            "category_code": "museum",
            "name": "Музей Аджарии",
            "description": "Краеведческий музей.",
            "visit_duration_min": 60,
        },
    )
    assert upd.status_code == 200
    status = (await client.get("/api/kb/embeddings/status", headers=expert)).json()
    assert status["stale"] == 1 and status["up_to_date"] == 0

    unavailable = await client.post("/api/kb/embeddings/rebuild", headers=expert, json={"only_stale": True})
    assert unavailable.status_code == 503 and unavailable.json()["code"] == "ai_unavailable"

    fake_ai.down.clear()
    rebuilt = (await client.post("/api/kb/embeddings/rebuild", headers=expert, json={"only_stale": True})).json()
    assert rebuilt == {"processed": 16, "skipped": 0, "failed": 0}
    again = (await client.post("/api/kb/embeddings/rebuild", headers=expert, json={"only_stale": True})).json()
    assert again == {"processed": 0, "skipped": 16, "failed": 0}
    async with get_session_factory()() as s:
        emb = (await s.scalars(select(AttractionEmbedding))).all()
    assert len(emb) == 16 and all(e.dim == 8 and len(e.vector) == 8 for e in emb)
