"""Шифрование полей AES-256-GCM: в БД лежат bytea, а не открытый текст."""

import httpx
import pytest
from sqlalchemy import text

from app.db import get_session_factory
from app.security.crypto import CryptoError, decrypt_str, encrypt_str
from app.security.passwords import hash_password, verify_password
from tests.conftest import profile_payload


def test_encrypt_roundtrip_and_format() -> None:
    blob = encrypt_str("Иван Иванов")
    assert blob[0] == 1 and len(blob) == 1 + 12 + len("Иван Иванов".encode()) + 16
    assert decrypt_str(blob) == "Иван Иванов"
    assert encrypt_str("Иван Иванов") != blob  # случайный nonce
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(CryptoError):
        decrypt_str(tampered)


def test_argon2id_hash() -> None:
    hashed = hash_password("Secret123")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "Secret123") and not verify_password(hashed, "secret123")


async def test_personal_data_stored_encrypted(client: httpx.AsyncClient, seeded) -> None:
    pair = (
        await client.post(
            "/api/auth/register",
            json={"email": "anna@example.by", "password": "Secret123", "full_name": "Анна Петрова"},
        )
    ).json()
    headers = {"Authorization": f"Bearer {pair['access_token']}"}
    interests = "средневековые замки и крафтовое пиво"
    resp = await client.post("/api/profiles", json=profile_payload(interests_text=interests), headers=headers)
    assert resp.status_code == 201

    async with get_session_factory()() as s:
        name_enc, password_hash = (await s.execute(text("SELECT full_name_enc, password_hash FROM users"))).one()
        interests_enc = (await s.execute(text("SELECT interests_text_enc FROM preference_profiles"))).scalar_one()
        coltype = (
            await s.execute(
                text(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_name = 'users' AND column_name = 'full_name_enc'"
                )
            )
        ).scalar_one()
    assert coltype == "bytea"
    assert isinstance(name_enc, bytes) and "Анна".encode() not in name_enc
    assert "Secret123" not in password_hash
    assert interests.encode() not in interests_enc and decrypt_str(interests_enc) == interests

    # Снимок профиля в журнале запусков тоже не содержит открытого текста интересов.
    run = await client.post("/api/recommendations", json={"profile_id": resp.json()["id"]}, headers=headers)
    assert run.status_code in (200, 201)
    async with get_session_factory()() as s:
        snapshot = (await s.execute(text("SELECT profile_snapshot::text FROM recommendation_runs"))).scalar_one()
    assert "замки" not in snapshot and "interests_text_enc" in snapshot
    assert run.json()["profile"]["interests_text"] == interests
    assert "interests_text_enc" not in run.json()["profile"]
