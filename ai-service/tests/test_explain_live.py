"""Живой тест обоснования с Ollama (qwen3:4b). Запуск: .venv\\Scripts\\python -m pytest -m ollama"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.features.explain.facts import facts_text
from app.features.explain.grounding import check_text
from app.features.explain.schemas import ExplainRequest
from app.features.explain.service import build_facts
from app.main import create_app
from tests.conftest import DIPLOMA_FEATURES
from tests.test_explain import REQUEST

pytestmark = pytest.mark.ollama

TOKEN = "live-test-token"
H = {"X-Service-Token": TOKEN}


@pytest.fixture(scope="module")
def live() -> TestClient:
    settings = Settings(ai_service_token=SecretStr(TOKEN), edition="diploma")
    with TestClient(create_app(settings, features=dict(DIPLOMA_FEATURES))) as c:
        yield c


def test_explain_live_grounded(live) -> None:
    body = live.post("/v1/explain", json=REQUEST, headers=H).json()
    assert body["meta"]["prompt_version"] == "explain@1"
    assert body["mode"] == "llm", body["meta"]
    req = ExplainRequest.model_validate(REQUEST)
    assert check_text(body["text"], build_facts(req, facts_text(req))) == []
    assert "Анталь" in body["text"]
