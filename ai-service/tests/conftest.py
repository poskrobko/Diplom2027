"""Фикстуры: приложение с фейковыми провайдерами моделей (живая Ollama не нужна)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import DEFAULT_SHARED_DIR, Settings, resolve_features
from app.llm.base import ProviderError
from app.main import create_app

TOKEN = "test-service-token"


class FakeLLM:
    """LLM-заглушка: отдаёт заранее заданные ответы (строки) или бросает исключения."""

    name = "ollama"
    model = "fake-llm"

    def __init__(self, responses: list[Any] | None = None, healthy: bool = True) -> None:
        self.responses = list(responses or [])
        self.calls: list[list[dict[str, str]]] = []
        self.healthy = healthy

    async def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        self.calls.append(messages)
        if not self.responses:
            raise ProviderError("нет ответа", kind="connect")
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    async def health(self) -> bool:
        return self.healthy

    async def aclose(self) -> None:
        pass


def hash_vector(text: str, dim: int = 16) -> np.ndarray:
    seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:4], "little")
    v = np.random.default_rng(seed).normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


class FakeEmbedder:
    """Эмбеддинги-заглушка: фиксированные векторы по словарю, иначе — псевдослучайные по хешу."""

    name = "ollama"
    model = "fake-embed"

    def __init__(self, mapping: dict[str, list[float]] | None = None, dim: int = 16, fail: bool = False) -> None:
        self.mapping = mapping or {}
        self.dim = dim
        self.fail = fail
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> np.ndarray:
        self.calls.append(list(texts))
        if self.fail:
            raise ProviderError("Нет соединения с сервером модели", kind="connect")
        rows = []
        for t in texts:
            v = np.asarray(self.mapping[t], dtype=np.float32) if t in self.mapping else hash_vector(t, self.dim)
            rows.append(v / np.linalg.norm(v))
        return np.vstack(rows)

    async def health(self) -> bool:
        return not self.fail

    async def aclose(self) -> None:
        pass


def make_settings(**overrides: Any) -> Settings:
    base = {
        "ai_service_token": SecretStr(TOKEN),
        "edition": "coursework",
        "llm_timeout_s": 5.0,
        "embed_timeout_s": 5.0,
        "embed_dim": 16,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


@pytest.fixture
def auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


@pytest.fixture
def make_client() -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def factory(
        llm: FakeLLM | None = None,
        embedder: FakeEmbedder | None = None,
        features: dict[str, bool] | None = None,
        **settings: Any,
    ) -> TestClient:
        app = create_app(
            make_settings(**settings),
            llm=llm or FakeLLM(),
            embedder=embedder or FakeEmbedder(),
            features=features if features is not None else {},
        )
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


# Набор флагов редакции diploma из shared/features.json (без переопределений окружения).
DIPLOMA_FEATURES = resolve_features("diploma", DEFAULT_SHARED_DIR, overrides={})


@pytest.fixture
def diploma_client(make_client: Callable[..., TestClient]) -> TestClient:
    """Приложение редакции diploma (все дипломные флаги включены), модели — фейки."""
    return make_client(features=dict(DIPLOMA_FEATURES), edition="diploma")
