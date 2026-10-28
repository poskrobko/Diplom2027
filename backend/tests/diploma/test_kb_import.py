"""Импорт справочника: предпросмотр с ошибками, commit, повторный импорт, шаблоны, права (08 §9)."""

import json

import httpx
from sqlalchemy import text

from app.db import get_session_factory
from tests.diploma.conftest import table_counts
from tests.fake_ai import FakeAIService

HOTELS_CSV = (
    "country_iso;city;name;stars;rating;price_per_night_usd;distance_center_km;latitude;longitude;description;amenities\n"
    "TR;Анталья;Новый отель;4;8,7;110;1,5;36,88;30,70;Описание;wifi|pool\n"
    "TR;Анталья;Плохой отель;7;8;100;1;;;;\n"
    "TR;Атлантида;Отель-призрак;3;7;50;1;;;;\n"
    "TR;Анталья;Лара Бич Резорт;5;9,1;150;8;;;Обновлено;pool,spa\n"
    "TR;Анталья;Новый отель;4;8;110;1;;;;\n"
)


async def _upload(client, headers, entity, name, content, dry_run=True):
    return await client.post(
        "/api/kb/import",
        params={"entity": entity, "dry_run": str(dry_run).lower()},
        files={"file": (name, content.encode("utf-8") if isinstance(content, str) else content)},
        headers=headers,
    )


async def test_dry_run_then_commit(client: httpx.AsyncClient, expert: dict, seeded, fake_ai: FakeAIService) -> None:
    before = await table_counts()
    resp = await _upload(client, expert, "hotels", "hotels.csv", HOTELS_CSV)
    assert resp.status_code == 200, resp.text
    job = resp.json()
    assert job["status"] == "validated" and job["total"] == 5
    assert (job["created"], job["updated"], job["skipped"]) == (1, 1, 3)
    errors = {(e["row"], e["field"]): e["message"] for e in job["errors"]}
    assert errors == {
        (3, "stars"): "Звёздность должна быть от 1 до 5",
        (4, "city"): "Город «Атлантида» (TR) не найден",
        (6, "row"): "Запись повторяет строку 2",
    }
    after = await table_counts()
    assert {k: v for k, v in after.items() if not k.startswith("kb_import")} == {
        k: v for k, v in before.items() if not k.startswith("kb_import")
    }  # справочник не изменился

    commit = await client.post(f"/api/kb/import/{job['job_id']}/commit", headers=expert)
    assert commit.status_code == 200, commit.text
    done = commit.json()
    assert done["status"] == "imported" and done["committed_at"] and (done["created"], done["updated"]) == (1, 1)
    async with get_session_factory()() as s:
        new = (
            await s.execute(text("SELECT rating, distance_center_km, is_demo FROM hotels WHERE name = 'Новый отель'"))
        ).one()
        lara = (await s.execute(text("SELECT rating, description FROM hotels WHERE name = 'Лара Бич Резорт'"))).one()
        amenities = (
            await s.execute(
                text(
                    "SELECT array_agg(a.code ORDER BY a.code) FROM hotel_amenities ha"
                    " JOIN amenities a ON a.id = ha.amenity_id"
                    " JOIN hotels h ON h.id = ha.hotel_id WHERE h.name = 'Лара Бич Резорт'"
                )
            )
        ).scalar_one()
    assert (float(new.rating), float(new.distance_center_km), new.is_demo) == (8.7, 1.5, False)
    assert (float(lara.rating), lara.description) == (9.1, "Обновлено") and amenities == ["pool", "spa"]

    again = await client.post(f"/api/kb/import/{job['job_id']}/commit", headers=expert)
    assert again.status_code == 409 and again.json()["code"] == "import_committed"
    # Повторный импорт того же файла: изменений нет.
    repeat = (await _upload(client, expert, "hotels", "hotels.csv", HOTELS_CSV)).json()
    assert (repeat["created"], repeat["updated"], repeat["skipped"]) == (0, 0, 5)

    jobs = (await client.get("/api/kb/import/jobs", headers=expert)).json()
    assert jobs["total"] == 2 and jobs["items"][0]["errors_count"] == 3
    assert jobs["items"][1]["status"] == "imported" and jobs["items"][1]["created_by_email"] == "expert@example.by"
    detail = (await client.get(f"/api/kb/import/jobs/{job['job_id']}", headers=expert)).json()
    assert detail["status"] == "imported" and len(detail["errors"]) == 3


async def test_json_seed_format_and_direct_import(
    client: httpx.AsyncClient, expert: dict, seeded, fake_ai: FakeAIService
) -> None:
    attractions = [
        {
            "country_iso": "TR",
            "city": "Анталья",
            "name": "Музей Суна-Инан Кыралы",
            "category": "museum",
            "description": "Этнографический музей в старом городе.",
            "latitude": 36.884,
            "longitude": 30.704,
            "visit_duration_min": 60,
            "price_usd": 5,
            "popularity": 6,
            "opening_hours": "Tu-Su 09:00-18:00",
        },
        {"city_key": "unknown_city", "name": "X", "category": "museum", "description": "d", "visit_duration_min": 10},
        {
            "country_iso": "TR",
            "city": "Анталья",
            "name": "Y",
            "category": "spaceport",
            "description": "d",
            "visit_duration_min": 0,
        },
    ]
    resp = await _upload(
        client, expert, "attractions", "attractions.json", json.dumps(attractions, ensure_ascii=False), False
    )
    job = resp.json()
    assert job["status"] == "imported" and job["created"] == 1 and job["skipped"] == 2
    fields = {(e["row"], e["field"]) for e in job["errors"]}
    assert (2, "city") in fields and (3, "visit_duration_min") in fields
    async with get_session_factory()() as s:
        n = (
            await s.execute(text("SELECT count(*) FROM attractions WHERE name = 'Музей Суна-Инан Кыралы'"))
        ).scalar_one()
    assert n == 1
    assert "/v1/embed" in fake_ai.calls  # векторы новой достопримечательности пересчитаны в фоне

    climate = (
        "country_iso,city,month,avg_temp_c,precipitation_mm,sea_temp_c\nTR,Анталья,7,30,4,28\nTR,Анталья,13,1,1,\n"
    )
    cjob = (await _upload(client, expert, "climate", "climate.csv", climate)).json()
    assert cjob["updated"] == 1 and cjob["errors"] == [
        {"row": 3, "field": "month", "message": "Месяц должен быть от 1 до 12"}
    ]

    cities = [
        {
            "key": "side",
            "country_iso": "TR",
            "name": "Сиде",
            "latitude": 36.77,
            "longitude": 31.39,
            "avg_daily_cost_usd": 40,
            "flight_price_usd": 400,
            "flight_hours": 3.7,
            "scores": {"beach": 9, "culture": 6, "magic": 3},
        },
        {
            "country_iso": "XX",
            "name": "Нигде",
            "latitude": 0,
            "longitude": 0,
            "avg_daily_cost_usd": 40,
            "flight_price_usd": 400,
            "flight_hours": 3,
        },
    ]
    city_job = (await _upload(client, expert, "cities", "cities.json", json.dumps(cities, ensure_ascii=False))).json()
    assert city_job["status"] == "failed" and city_job["created"] == 0
    messages = {e["field"]: e["message"] for e in city_job["errors"]}
    assert (
        messages["scores"] == "Неизвестные оценки: magic" and messages["country_iso"] == "Страна с кодом XX не найдена"
    )
    failed_commit = await client.post(f"/api/kb/import/{city_job['job_id']}/commit", headers=expert)
    assert failed_commit.status_code == 400 and failed_commit.json()["code"] == "import_failed"


async def test_file_errors_templates_and_rights(client: httpx.AsyncClient, expert: dict, tourist: dict, seeded) -> None:
    broken = (await _upload(client, expert, "hotels", "h.json", "[{")).json()
    assert broken["status"] == "failed" and broken["errors"][0]["field"] == "file"
    assert broken["errors"][0]["message"].startswith("Некорректный JSON")
    cp1251 = (await _upload(client, expert, "hotels", "h.csv", "name;stars\nОтель;3\n".encode("cp1251"))).json()
    assert cp1251["errors"][0]["message"] == "Файл должен быть в кодировке UTF-8"
    bad_entity = await _upload(client, expert, "countries", "c.csv", "a;b\n1;2\n")
    assert bad_entity.status_code == 422

    for entity in ("cities", "hotels", "attractions", "climate"):
        csv_resp = await client.get("/api/kb/import/template", params={"entity": entity}, headers=expert)
        assert csv_resp.status_code == 200 and csv_resp.headers["content-type"].startswith("text/csv")
        assert f"template_{entity}.csv" in csv_resp.headers["content-disposition"]
        # Шаблон проходит проверку (страна TR и город Анталья есть в демо-данных).
        check = (await _upload(client, expert, entity, f"t_{entity}.csv", csv_resp.content)).json()
        assert check["errors"] == [], (entity, check["errors"])
        json_resp = await client.get(
            "/api/kb/import/template", params={"entity": entity, "format": "json"}, headers=expert
        )
        assert isinstance(json_resp.json(), list)

    assert (await _upload(client, tourist, "hotels", "h.csv", HOTELS_CSV)).status_code == 403
    assert (await client.get("/api/kb/import/jobs", headers=tourist)).status_code == 403
