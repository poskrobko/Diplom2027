"""Интеграционные тесты с живой Ollama. Запуск: .venv\\Scripts\\python -m pytest -m ollama"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.ollama

TOKEN = "live-test-token"


@pytest.fixture(scope="module")
def live() -> TestClient:
    settings = Settings(ai_service_token=SecretStr(TOKEN))
    with TestClient(create_app(settings, features={})) as c:
        yield c


H = {"X-Service-Token": TOKEN}


def test_health_live(live) -> None:
    body = live.get("/v1/health").json()
    assert body["llm"]["available"] is True, body
    assert body["embeddings"]["available"] is True, body


def test_embed_live_dim(live) -> None:
    body = live.post("/v1/embed", json={"items": [{"id": "a", "text": "Галатская башня, панорама Стамбула"}]},
                     headers=H).json()
    assert body["dim"] == 1024 and len(body["vectors"][0]["vector"]) == 1024
    assert body["meta"]["mode"] == "embeddings"


def test_match_items_live(live) -> None:
    req = {
        "query": "хочу посмотреть картины великих художников",
        "items": [
            {"id": 1, "text": "Музей Прадо. Одна из крупнейших художественных галерей мира"},
            {"id": 2, "text": "Пляж Барселонета. Городской песчаный пляж"},
        ],
    }
    body = live.post("/v1/match/items", json=req, headers=H).json()
    sims = {s["id"]: s["similarity"] for s in body["scores"]}
    assert body["mode"] == "embeddings" and sims[1] > sims[2]


def test_parse_profile_live(live) -> None:
    r = live.post(
        "/v1/profile/parse",
        json={"text": "Хочу в мае на море с ребёнком, до 2000 долларов, без визы", "today": "2026-10-27"},
        headers=H,
    )
    body = r.json()
    assert body["meta"]["mode"] == "llm", body["meta"]
    c = body["draft"]["constraints"]
    assert c["month"] == 5 and c["children"] == 1 and c["budget_usd"] == 2000 and c["visa_free_only"] is True
    assert "beach" in body["draft"]["interest_categories"]
