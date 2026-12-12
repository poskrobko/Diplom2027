"""Несколько профилей и версии (08 §7), сравнение подборок (08 §8)."""

import httpx
from sqlalchemy import text

from app.db import get_session_factory
from tests.conftest import profile_payload
from tests.diploma.conftest import city_id, make_profile, make_run
from tests.diploma.test_ahp import CONSISTENT


async def test_profile_limit(client: httpx.AsyncClient, tourist: dict) -> None:
    for i in range(5):
        await make_profile(client, tourist, name=f"Профиль {i + 1}")
    sixth = await client.post("/api/profiles", json=profile_payload(name="Шестой"), headers=tourist)
    assert sixth.status_code == 409
    assert sixth.json() == {"detail": "Можно создать не более 5 профилей", "code": "profile_limit", "fields": None}
    assert len((await client.get("/api/profiles", headers=tourist)).json()) == 5
    first = (await client.get("/api/profiles", headers=tourist)).json()[0]["id"]
    dup = await client.post(f"/api/profiles/{first}/duplicate", headers=tourist)
    assert dup.status_code == 409


async def test_versions_and_restore(client: httpx.AsyncClient, tourist: dict) -> None:
    pid = await make_profile(client, tourist)
    changed = profile_payload(constraints={"month": 8, "budget_byn": 3000}, weights={"beach": 2})
    assert (await client.put(f"/api/profiles/{pid}", json=changed, headers=tourist)).status_code == 200
    versions = (await client.get(f"/api/profiles/{pid}/versions", headers=tourist)).json()
    assert [(v["version_no"], v["reason"]) for v in versions] == [(2, "edit"), (1, "create")]
    assert versions[1]["summary"].startswith("Создание: «Отпуск летом», июль")
    assert "месяц: июль → август" in versions[0]["summary"]
    assert "бюджет: 4 000 \ue000 → 3 000 \ue000" in versions[0]["summary"]
    assert "Пляжный отдых 5 → 2" in versions[0]["summary"]

    v1 = (await client.get(f"/api/profiles/{pid}/versions/1", headers=tourist)).json()
    assert v1["profile"]["constraints"]["month"] == 7 and v1["profile"]["interests_text"].startswith("тёплое море")
    # Текст интересов в снимке версии зашифрован.
    async with get_session_factory()() as s:
        raw = (await s.execute(text("SELECT snapshot::text FROM profile_versions WHERE version_no = 1"))).scalar_one()
    assert "тёплое море" not in raw and "interests_text_enc" in raw

    restored = await client.post(f"/api/profiles/{pid}/versions/1/restore", headers=tourist)
    assert restored.status_code == 200
    assert restored.json()["constraints"]["month"] == 7 and restored.json()["weights"]["beach"] == 5
    versions = (await client.get(f"/api/profiles/{pid}/versions", headers=tourist)).json()
    assert versions[0]["version_no"] == 3 and versions[0]["reason"] == "restore"
    assert (await client.get(f"/api/profiles/{pid}/versions/9", headers=tourist)).status_code == 404
    assert (await client.post(f"/api/profiles/{pid}/versions/9/restore", headers=tourist)).status_code == 404


async def test_duplicate(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    pid = await make_profile(client, tourist)
    await client.put(f"/api/profiles/{pid}/ahp", json={"matrices": CONSISTENT}, headers=tourist)
    await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "ahp"}, headers=tourist)
    resp = await client.post(f"/api/profiles/{pid}/duplicate", headers=tourist)
    assert resp.status_code == 201, resp.text
    copy = resp.json()
    assert copy["name"] == "Отпуск летом (копия)" and copy["id"] != pid
    original = (await client.get(f"/api/profiles/{pid}", headers=tourist)).json()
    assert {k: v for k, v in copy.items() if k not in {"id", "name", "created_at", "updated_at"}} == {
        k: v for k, v in original.items() if k not in {"id", "name", "created_at", "updated_at"}
    }
    ahp = (await client.get(f"/api/profiles/{copy['id']}/ahp", headers=tourist)).json()
    assert ahp["weight_mode"] == "ahp" and ahp["consistent"] is True
    versions = (await client.get(f"/api/profiles/{copy['id']}/versions", headers=tourist)).json()
    assert [v["reason"] for v in versions] == ["create"]
    other = await client.post(
        "/api/auth/register", json={"email": "d@example.by", "password": "Secret123", "full_name": "Другой"}
    )
    foreign = await client.post(
        f"/api/profiles/{pid}/duplicate", headers={"Authorization": f"Bearer {other.json()['access_token']}"}
    )
    assert foreign.status_code == 404


async def test_compare(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    run = await make_run(client, tourist, await make_profile(client, tourist))
    ids = []
    for name in ("Анталья", "Стамбул"):
        sel = await client.post(
            "/api/selections", json={"run_id": run["run_id"], "city_id": await city_id(name)}, headers=tourist
        )
        ids.append(sel.json()["id"])
    resp = await client.get("/api/selections/compare", params={"ids": f"{ids[0]},{ids[1]}"}, headers=tourist)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [s["id"] for s in body["selections"]] == ids and body["selections"][0]["route"] is None
    rows = {c["code"]: c for c in body["criteria"]}
    cost = rows["trip_cost"]
    assert cost["values"][str(ids[0])] == {
        "raw": 3315,
        "display": "3 315 \ue000",
        "normalized": cost["values"][str(ids[0])]["normalized"],
    }
    assert cost["best"] == str(ids[0])  # min-критерий: Анталья дешевле Стамбула
    assert rows["culture"]["best"] == str(ids[1]) and rows["culture"]["direction"] == "max"

    assert (await client.get("/api/selections/compare", params={"ids": str(ids[0])}, headers=tourist)).json()[
        "fields"
    ] == {"ids": "Выберите от 2 до 3 подборок"}
    bad = await client.get("/api/selections/compare", params={"ids": "1,x"}, headers=tourist)
    assert bad.status_code == 422
    missing = await client.get("/api/selections/compare", params={"ids": f"{ids[0]},999999"}, headers=tourist)
    assert missing.status_code == 404
    # Маршрут /selections/{id} по-прежнему работает рядом с /selections/compare.
    assert (await client.get(f"/api/selections/{ids[0]}", headers=tourist)).status_code == 200
