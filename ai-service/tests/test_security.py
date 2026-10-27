"""Авторизация межсервисных вызовов токеном X-Service-Token и формат ошибок."""

from __future__ import annotations

import pytest

from app.security import verify_token

PROTECTED = [
    ("get", "/v1/methods", None),
    ("post", "/v1/rank", {"method": "topsis", "criteria": [], "alternatives": []}),
    ("post", "/v1/embed", {"items": [{"id": "a", "text": "x"}]}),
    ("post", "/v1/match/groups", {"query": "x", "groups": []}),
    ("post", "/v1/match/items", {"query": "x", "items": []}),
    ("post", "/v1/profile/parse", {"text": "в мае на море"}),
]


@pytest.mark.parametrize(("method", "path", "body"), PROTECTED)
def test_missing_token_401(client, method, path, body) -> None:
    r = getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)
    assert r.status_code == 401
    assert r.json() == {"detail": r.json()["detail"], "code": "unauthorized"}
    assert "токен" in r.json()["detail"]


@pytest.mark.parametrize(("method", "path", "body"), PROTECTED)
def test_wrong_token_401(client, method, path, body) -> None:
    headers = {"X-Service-Token": "wrong"}
    kwargs = {"json": body} if body is not None else {}
    assert getattr(client, method)(path, headers=headers, **kwargs).status_code == 401


def test_valid_token(client, auth) -> None:
    assert client.get("/v1/methods", headers=auth).status_code == 200


def test_health_without_token(client) -> None:
    r = client.get("/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["edition"] == "coursework" and body["methods"] == ["topsis"]
    assert body["llm"]["available"] is True and body["llm"]["breaker"] == "closed"
    assert body["embeddings"]["dim"] == 16


def test_empty_configured_token_rejects_everything(make_client) -> None:
    from pydantic import SecretStr

    c = make_client(ai_service_token=SecretStr(""))
    assert c.get("/v1/methods", headers={"X-Service-Token": ""}).status_code == 401


def test_verify_token_constant_time_compare() -> None:
    assert verify_token("abc", "abc") is True
    assert verify_token("abc", "abd") is False
    assert verify_token("abc", None) is False
    assert verify_token("", "") is False
    assert verify_token("пароль", "пароль") is True


def test_not_found_format(client, auth) -> None:
    r = client.get("/v1/nope", headers=auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found"
