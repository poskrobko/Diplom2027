"""Регистрация, вход, ротация refresh, роли, блокировка, ограничение попыток."""

import httpx
from sqlalchemy import text

from app.db import get_session_factory
from app.security.tokens import hash_refresh_token
from tests.conftest import make_user

REG = {"email": "Ivan@Example.BY", "password": "Secret123", "full_name": "  Иван   Иванов "}


async def test_register_login_me(client: httpx.AsyncClient) -> None:
    resp = await client.post("/api/auth/register", json=REG)
    assert resp.status_code == 201
    pair = resp.json()
    assert pair["token_type"] == "bearer" and pair["expires_in"] == 900
    assert pair["user"] == {
        **pair["user"],
        "email": "ivan@example.by",
        "full_name": "Иван Иванов",
        "role": "tourist",
        "is_active": True,
    }

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {pair['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == "ivan@example.by"

    login = await client.post("/api/auth/login", json={"email": "IVAN@example.by", "password": "Secret123"})
    assert login.status_code == 200 and login.json()["user"]["id"] == pair["user"]["id"]


async def test_register_validation_and_duplicate(client: httpx.AsyncClient) -> None:
    weak = await client.post("/api/auth/register", json={**REG, "password": "onlyletters"})
    assert weak.status_code == 422
    body = weak.json()
    assert body["code"] == "validation_error"
    assert "хотя бы одну букву и одну цифру" in body["fields"]["password"]
    bad_email = await client.post("/api/auth/register", json={**REG, "email": "не-почта"})
    assert bad_email.json()["fields"]["email"] == "Некорректный адрес электронной почты"

    assert (await client.post("/api/auth/register", json=REG)).status_code == 201
    dup = await client.post("/api/auth/register", json={**REG, "email": "ivan@example.by"})
    assert dup.status_code == 409 and dup.json()["code"] == "email_taken"


async def test_login_wrong_password_and_rate_limit(client: httpx.AsyncClient) -> None:
    await client.post("/api/auth/register", json=REG)
    for _ in range(5):
        resp = await client.post("/api/auth/login", json={"email": "ivan@example.by", "password": "Wrong1234"})
        assert resp.status_code == 401
        assert resp.json() == {"detail": "Неверный email или пароль", "code": "invalid_credentials", "fields": None}
    blocked = await client.post("/api/auth/login", json={"email": "ivan@example.by", "password": "Secret123"})
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Слишком много попыток, повторите позже"


async def test_refresh_rotation_and_reuse_detection(client: httpx.AsyncClient) -> None:
    pair = (await client.post("/api/auth/register", json=REG)).json()
    first = pair["refresh_token"]

    rotated = await client.post("/api/auth/refresh", json={"refresh_token": first})
    assert rotated.status_code == 200
    second = rotated.json()["refresh_token"]
    assert second != first

    # В БД хранится только SHA-256, старый токен отозван.
    async with get_session_factory()() as s:
        rows = (await s.execute(text("SELECT token_hash, revoked_at FROM refresh_tokens ORDER BY id"))).all()
    assert rows[0][0] == hash_refresh_token(first) and rows[0][1] is not None
    assert all(first not in r[0] and second not in r[0] for r in rows)

    reuse = await client.post("/api/auth/refresh", json={"refresh_token": first})
    assert reuse.status_code == 401 and reuse.json()["code"] == "token_reused"
    # Повторное использование отзывает все токены пользователя, включая свежий.
    after = await client.post("/api/auth/refresh", json={"refresh_token": second})
    assert after.status_code == 401

    unknown = await client.post("/api/auth/refresh", json={"refresh_token": "nonexistent"})
    assert unknown.status_code == 401 and unknown.json()["code"] == "invalid_token"


async def test_logout_revokes_refresh(client: httpx.AsyncClient) -> None:
    pair = (await client.post("/api/auth/register", json=REG)).json()
    headers = {"Authorization": f"Bearer {pair['access_token']}"}
    assert (
        await client.post("/api/auth/logout", json={"refresh_token": pair["refresh_token"]}, headers=headers)
    ).status_code == 204
    resp = await client.post("/api/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert resp.status_code == 401


async def test_auth_required_and_roles(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/auth/me")).json()["code"] == "unauthorized"
    bad = await client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"})
    assert bad.status_code == 401

    tourist = await make_user(client, "t@example.by")
    expert = await make_user(client, "e@example.by", "expert")
    admin = await make_user(client, "a@example.by", "admin")
    assert (await client.get("/api/kb/countries", headers=tourist)).status_code == 403
    assert (await client.get("/api/kb/countries", headers=expert)).status_code == 200
    assert (await client.get("/api/kb/countries", headers=admin)).status_code == 200
    assert (await client.get("/api/admin/users", headers=expert)).status_code == 403
    forbidden = await client.get("/api/admin/users", headers=tourist)
    assert forbidden.json() == {
        "detail": "Недостаточно прав для выполнения операции",
        "code": "forbidden",
        "fields": None,
    }
    assert (await client.get("/api/admin/users", headers=admin)).status_code == 200
    assert (await client.get("/api/profiles", headers=expert)).status_code == 200


async def test_blocked_user(client: httpx.AsyncClient) -> None:
    admin = await make_user(client, "a@example.by", "admin")
    pair = (await client.post("/api/auth/register", json=REG)).json()
    user_headers = {"Authorization": f"Bearer {pair['access_token']}"}
    resp = await client.patch(f"/api/admin/users/{pair['user']['id']}", json={"is_active": False}, headers=admin)
    assert resp.status_code == 200 and resp.json()["is_active"] is False

    me = await client.get("/api/auth/me", headers=user_headers)
    assert me.status_code == 403 and me.json()["detail"] == "Учётная запись заблокирована"
    login = await client.post("/api/auth/login", json={"email": "ivan@example.by", "password": "Secret123"})
    assert login.status_code == 403 and login.json()["code"] == "user_blocked"
    refresh = await client.post("/api/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert refresh.status_code == 401  # при блокировке все refresh-токены отозваны
