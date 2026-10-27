"""HTTP-адаптеры моделей (Ollama, OpenAI-совместимый) — через respx, без сети."""

from __future__ import annotations

import json

import httpx
import numpy as np
import pytest
import respx

from app.embeddings.ollama import OllamaEmbeddingProvider
from app.llm.base import ProviderError
from app.llm.ollama import OllamaProvider, model_matches
from app.llm.openai_compatible import OpenAICompatibleProvider

BASE = "http://ollama.test"


@respx.mock
async def test_ollama_chat_payload() -> None:
    route = respx.post(f"{BASE}/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"role": "assistant", "content": '{"month": 5}'}})
    )
    p = OllamaProvider(BASE, "qwen3:4b")
    schema = {"type": "object"}
    out = await p.chat_json([{"role": "user", "content": "в мае"}], schema)
    assert out == '{"month": 5}'
    sent = json.loads(route.calls[0].request.content)
    assert sent["model"] == "qwen3:4b" and sent["think"] is False and sent["stream"] is False
    assert sent["format"] == schema and sent["options"]["temperature"] == 0
    await p.aclose()


@respx.mock
async def test_ollama_errors_wrapped() -> None:
    respx.post(f"{BASE}/api/chat").mock(return_value=httpx.Response(500, json={"error": "boom"}))
    p = OllamaProvider(BASE, "qwen3:4b")
    with pytest.raises(ProviderError) as ei:
        await p.chat_json([], {})
    assert ei.value.kind == "http"
    respx.post(f"{BASE}/api/chat").mock(side_effect=httpx.ConnectError("нет"))
    with pytest.raises(ProviderError) as ei:
        await p.chat_json([], {})
    assert ei.value.kind == "connect"
    respx.post(f"{BASE}/api/chat").mock(side_effect=httpx.ReadTimeout("долго"))
    with pytest.raises(ProviderError) as ei:
        await p.chat_json([], {})
    assert ei.value.kind == "timeout"
    await p.aclose()


@respx.mock
async def test_ollama_health_checks_model_presence() -> None:
    respx.get(f"{BASE}/api/tags").mock(
        return_value=httpx.Response(200, json={"models": [{"name": "qwen3:4b"}, {"name": "bge-m3:latest"}]})
    )
    assert await OllamaProvider(BASE, "qwen3:4b").health() is True
    assert await OllamaEmbeddingProvider(BASE, "bge-m3").health() is True
    assert await OllamaProvider(BASE, "llama3:8b").health() is False
    assert model_matches("bge-m3", "bge-m3:latest") and not model_matches("qwen3", "qwen3:4b")


@respx.mock
async def test_ollama_health_unreachable() -> None:
    respx.get(f"{BASE}/api/tags").mock(side_effect=httpx.ConnectError("нет"))
    assert await OllamaProvider(BASE, "qwen3:4b").health() is False


@respx.mock
async def test_ollama_embed_batches_and_normalizes() -> None:
    def reply(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        return httpx.Response(200, json={"embeddings": [[3.0, 4.0] for _ in texts]})

    route = respx.post(f"{BASE}/api/embed").mock(side_effect=reply)
    p = OllamaEmbeddingProvider(BASE, "bge-m3", batch_size=64)
    out = await p.embed([f"t{i}" for i in range(130)])
    assert out.shape == (130, 2)
    assert [len(json.loads(c.request.content)["input"]) for c in route.calls] == [64, 64, 2]
    assert np.allclose(np.linalg.norm(out, axis=1), 1.0)
    assert out[0] == pytest.approx([0.6, 0.8])
    await p.aclose()


@respx.mock
async def test_ollama_embed_count_mismatch() -> None:
    respx.post(f"{BASE}/api/embed").mock(return_value=httpx.Response(200, json={"embeddings": [[1.0]]}))
    with pytest.raises(ProviderError):
        await OllamaEmbeddingProvider(BASE, "bge-m3").embed(["a", "b"])


@respx.mock
async def test_openai_compatible_payload() -> None:
    route = respx.post("http://llm.test/v1/chat/completions").mock(
        return_value=httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
    )
    p = OpenAICompatibleProvider("http://llm.test/v1", "gpt-x", api_key="k")
    assert await p.chat_json([{"role": "user", "content": "x"}], {"type": "object"}) == "{}"
    req = route.calls[0].request
    sent = json.loads(req.content)
    assert sent["temperature"] == 0 and sent["response_format"]["type"] == "json_schema"
    assert req.headers["Authorization"] == "Bearer k"
    await p.aclose()
