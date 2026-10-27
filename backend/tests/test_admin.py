"""Администрирование: пользователи, критерии, журнал ИИ, резервные копии, состояние системы."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.security.crypto import backup_cipher, decrypt_bytes
from app.services import backup as backup_service
from tests.conftest import make_user, profile_payload
from tests.fake_ai import FakeAIService


async def test_users_admin(client: httpx.AsyncClient, admin: dict) -> None:
    await make_user(client, "petr@example.by")
    await make_user(client, "olga@example.by", "expert")
    page = (await client.get("/api/admin/users", headers=admin)).json()
    assert page["total"] == 3 and page["items"][0]["full_name"] == "Тестовый Пользователь"
    experts = (await client.get("/api/admin/users", headers=admin, params={"role": "expert"})).json()
    assert [u["email"] for u in experts["items"]] == ["olga@example.by"]
    found = (await client.get("/api/admin/users", headers=admin, params={"search": "PETR"})).json()
    assert [u["email"] for u in found["items"]] == ["petr@example.by"]

    petr = found["items"][0]
    upd = await client.patch(f"/api/admin/users/{petr['id']}", headers=admin, json={"role": "expert"})
    assert upd.json()["role"] == "expert"

    me = (await client.get("/api/auth/me", headers=admin)).json()
    for patch in ({"role": "tourist"}, {"is_active": False}):
        resp = await client.patch(f"/api/admin/users/{me['id']}", headers=admin, json=patch)
        assert resp.status_code == 400 and resp.json()["code"] == "self_modification"
    assert (await client.patch("/api/admin/users/9999", headers=admin, json={"role": "expert"})).status_code == 404
    bad = await client.patch(f"/api/admin/users/{petr['id']}", headers=admin, json={"role": "god"})
    assert bad.status_code == 422


async def test_criteria_admin(client: httpx.AsyncClient, admin: dict) -> None:
    all_criteria = (await client.get("/api/admin/criteria", headers=admin)).json()
    assert len(all_criteria) == 16
    resp = await client.patch(
        "/api/admin/criteria/nightlife", headers=admin, json={"is_active": False, "name": "Ночная жизнь и бары"}
    )
    assert resp.json()["is_active"] is False and resp.json()["name"] == "Ночная жизнь и бары"
    public = [c["code"] for c in (await client.get("/api/reference/criteria")).json()]
    assert "nightlife" not in public and len(public) == 15
    assert (await client.patch("/api/admin/criteria/nope", headers=admin, json={})).status_code == 404


async def test_ai_log_and_stats(
    client: httpx.AsyncClient, admin: dict, tourist: dict, seeded, fake_ai: FakeAIService
) -> None:
    profile = (await client.post("/api/profiles", json=profile_payload(), headers=tourist)).json()
    await client.post("/api/recommendations", json={"profile_id": profile["id"]}, headers=tourist)
    fake_ai.down.add("/v1/rank")
    await client.post("/api/recommendations", json={"profile_id": profile["id"]}, headers=tourist)

    log = (await client.get("/api/admin/ai-log", headers=admin)).json()
    assert log["total"] == 4
    assert {e["user_email"] for e in log["items"]} == {"tourist@example.by"}
    errors = (await client.get("/api/admin/ai-log", headers=admin, params={"status": "error"})).json()
    assert [(e["operation"], e["status"]) for e in errors["items"]] == [("rank", "error")]
    assert "Нет соединения" in errors["items"][0]["error_text"]

    stats = (await client.get("/api/admin/ai-log/stats", headers=admin)).json()
    assert stats["total"] == 4 and stats["ok"] == 3 and stats["error"] == 1 and stats["fallback"] == 0
    assert stats["by_operation"]["rank"]["total"] == 2 and stats["by_operation"]["interest_match"]["ok"] == 2


async def test_system_info(client: httpx.AsyncClient, admin: dict, fake_ai: FakeAIService) -> None:
    info = (await client.get("/api/admin/system", headers=admin)).json()
    assert info["edition"] == "coursework" and info["db"]["status"] == "ok"
    assert info["db"]["migrations"] == "cw0001"
    assert info["ai_service"]["status"] == "ok" and info["ai_service"]["llm"]["model"] == "fake-llm"
    fake_ai.down.add("all")
    info = (await client.get("/api/admin/system", headers=admin)).json()
    assert info["ai_service"] == {"status": "unavailable", "llm": None, "embeddings": None}


async def test_backup_creates_encrypted_dump(
    client: httpx.AsyncClient, admin: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, session: AsyncSession
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "backups_dir", tmp_path)
    monkeypatch.setattr(settings, "backups_keep", 2)
    if backup_service.pg_tool(settings, "pg_dump") == "pg_dump":
        pytest.skip("pg_dump не найден")

    resp = await client.post("/api/admin/backups", headers=admin)
    assert resp.status_code == 201, resp.text
    backup = resp.json()
    assert backup["status"] == "ok" and backup["created_by_email"] == "admin@example.by"
    file = tmp_path / backup["file_name"]
    assert file.exists() and backup["size_bytes"] == file.stat().st_size
    raw = decrypt_bytes(file.read_bytes(), backup_cipher())
    assert raw.startswith(b"PGDMP")  # формат pg_dump -Fc
    assert b"PGDMP" not in file.read_bytes()[:64]

    # Ротация: хранится не больше backups_keep копий.
    for stamp in ("20200101_000000", "20200102_000000"):
        (tmp_path / f"tourpodbor_{stamp}.dump.enc").write_bytes(b"old")
    backup_service.rotate(tmp_path, 2)
    assert sorted(p.name for p in tmp_path.iterdir())[0] == "tourpodbor_20200102_000000.dump.enc"
    assert len(list(tmp_path.iterdir())) == 2

    listed = (await client.get("/api/admin/backups", headers=admin)).json()
    assert listed[0]["file_name"] == backup["file_name"]


async def test_backup_failure_recorded(
    client: httpx.AsyncClient, admin: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "backups_dir", tmp_path)
    monkeypatch.setattr(settings, "pg_bin", str(tmp_path / "missing"))
    monkeypatch.setenv("PG_BIN", str(tmp_path / "missing"))
    monkeypatch.setenv("PATH", "")
    resp = await client.post("/api/admin/backups", headers=admin)
    assert resp.status_code == 500 and resp.json()["code"] == "backup_failed"
    listed = (await client.get("/api/admin/backups", headers=admin)).json()
    assert listed[0]["status"] == "error" and "pg_dump" in listed[0]["error_text"]
