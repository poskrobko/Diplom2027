"""LLM через Ollama (/api/chat со структурированным выводом)."""

from __future__ import annotations

from typing import Any

import httpx

from app.llm.base import ProviderError


def model_matches(wanted: str, available: str) -> bool:
    """`qwen3:4b` == `qwen3:4b`, `bge-m3` == `bge-m3:latest`."""
    def norm(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    return norm(wanted) == norm(available)


async def ollama_has_model(client: httpx.AsyncClient, model: str, timeout: float) -> bool:
    try:
        resp = await client.get("/api/tags", timeout=timeout)
        resp.raise_for_status()
        names = [m.get("name") or m.get("model") or "" for m in resp.json().get("models", [])]
    except (httpx.HTTPError, ValueError):
        return False
    return any(model_matches(model, n) for n in names)


def wrap_httpx_error(exc: Exception) -> ProviderError:
    if isinstance(exc, httpx.TimeoutException):
        return ProviderError("Тайм-аут обращения к модели", kind="timeout")
    if isinstance(exc, httpx.ConnectError):
        return ProviderError("Нет соединения с сервером модели", kind="connect")
    if isinstance(exc, httpx.HTTPStatusError):
        return ProviderError(f"Сервер модели вернул HTTP {exc.response.status_code}", kind="http")
    return ProviderError(f"Ошибка обращения к модели: {type(exc).__name__}")


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float = 60.0,
        health_timeout_s: float = 3.0,
        num_predict: int = 600,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self.num_predict = num_predict
        self.health_timeout_s = health_timeout_s
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=5.0),
            transport=transport,
        )

    async def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "format": schema,
            # num_predict ограничивает «зацикливание» модели при генерации.
            "options": {"temperature": 0, "num_predict": self.num_predict},
        }
        try:
            resp = await self._client.post("/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise wrap_httpx_error(exc) from exc
        except ValueError as exc:
            raise ProviderError("Сервер модели вернул не JSON", kind="format") from exc
        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str):
            raise ProviderError("В ответе модели нет текста", kind="format")
        return content

    async def health(self) -> bool:
        return await ollama_has_model(self._client, self.model, self.health_timeout_s)

    async def aclose(self) -> None:
        await self._client.aclose()
