"""Редакции: в coursework дипломных функций нет (404 / 400), в diploma доступны все; флаги по отдельности.

Как прогоняется диплом: тесты дипломных функций используют фикстуру `diploma_client`
(флаги редакции diploma из shared/features.json); `test_diploma_edition_from_settings` собирает
приложение из Settings(edition="diploma") без явных флагов — как при запуске с EDITION=diploma.
Курсовые тесты явно используют редакцию coursework, поэтому весь набор проходит при любом EDITION.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import FakeEmbedder, FakeLLM, make_settings
from tests.test_topsis import EXAMPLE_REQUEST

RANK_BODY = {k: v for k, v in EXAMPLE_REQUEST.items() if k != "method"}
NEW_ENDPOINTS = [
    ("/v1/rank/consensus", RANK_BODY),
    ("/v1/sensitivity", EXAMPLE_REQUEST),
    ("/v1/ahp/weights", {"matrices": [{"code": "x", "items": ["a", "b"], "upper": [[3]]}]}),
    ("/v1/route", {"start": {"lat": 41.38, "lon": 2.17}, "days": 1, "items": []}),
    ("/v1/explain", {"cities": [{"id": 1, "name": "Батуми", "rank": 1, "score": 0.7}]}),
    ("/v1/profile/learn", {"weights": {"beach": 3}, "utilities": {"beach": 0.5}, "rating": 4}),
]


@pytest.mark.parametrize(("path", "body"), NEW_ENDPOINTS)
def test_coursework_has_no_diploma_endpoints(client, auth, path, body) -> None:
    r = client.post(path, json=body, headers=auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found"


@pytest.mark.parametrize("method", ["saw", "vikor", "ahp", "sensitivity"])
def test_coursework_rank_methods_unavailable(client, auth, method) -> None:
    r = client.post("/v1/rank", json={**EXAMPLE_REQUEST, "method": method}, headers=auth)
    assert r.status_code == 400 and r.json()["code"] == "method_unavailable"


def test_coursework_methods_and_health(client, auth) -> None:
    assert [m["code"] for m in client.get("/v1/methods", headers=auth).json()] == ["topsis"]
    body = client.get("/v1/health").json()
    assert body["edition"] == "coursework" and body["methods"] == ["topsis"]


@pytest.mark.parametrize(("path", "body"), NEW_ENDPOINTS)
def test_diploma_endpoints_available(diploma_client, auth, path, body) -> None:
    r = diploma_client.post(path, json=body, headers=auth)
    assert r.status_code == 200, r.json()
    assert diploma_client.post(path, json=body).status_code == 401  # без служебного токена


def test_diploma_methods(diploma_client, auth) -> None:
    codes = [m["code"] for m in diploma_client.get("/v1/methods", headers=auth).json()]
    assert codes == ["topsis", "saw", "vikor"]
    assert diploma_client.get("/v1/health").json()["methods"] == ["topsis", "saw", "vikor"]


def test_diploma_edition_from_settings(auth, monkeypatch) -> None:
    for key in [k for k in os.environ if k.startswith("FEATURE_")]:
        monkeypatch.delenv(key)  # проверяем «чистую» редакцию без переопределений окружения
    app = create_app(make_settings(edition="diploma"), llm=FakeLLM(), embedder=FakeEmbedder())
    with TestClient(app) as c:
        assert c.get("/v1/health").json()["edition"] == "diploma"
        for path, body in NEW_ENDPOINTS:
            assert c.post(path, json=body, headers=auth).status_code == 200, path


def test_single_flag_enables_only_its_endpoint(make_client, auth) -> None:
    c = make_client(features={"route": True})
    statuses = {path: c.post(path, json=body, headers=auth).status_code for path, body in NEW_ENDPOINTS}
    assert statuses.pop("/v1/route") == 200
    assert set(statuses.values()) == {404}
    assert [m["code"] for m in c.get("/v1/methods", headers=auth).json()] == ["topsis"]


def test_contributions_sum_to_score_all_methods(diploma_client, auth) -> None:
    for method in ("topsis", "saw", "vikor"):
        body = diploma_client.post("/v1/rank", json={**EXAMPLE_REQUEST, "method": method}, headers=auth).json()
        for row in body["ranking"]:
            assert sum(row["contributions"].values()) == pytest.approx(row["score"], abs=1e-9), method
