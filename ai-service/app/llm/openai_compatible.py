"""Резервный провайдер: любой OpenAI-совместимый API (/chat/completions, response_format json_schema)."""

from __future__ import annotations

from typing import Any

import httpx

from app.llm.base import ProviderError
from app.llm.ollama import wrap_httpx_error


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: float = 60.0,
        health_timeout_s: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.health_timeout_s = health_timeout_s
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers=headers,
            timeout=httpx.Timeout(timeout_s, connect=5.0),
            transport=transport,
        )

    async def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": schema},
            },
        }
        try:
            resp = await self._client.post("/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise wrap_httpx_error(exc) from exc
        except ValueError as exc:
            raise ProviderError("Сервер модели вернул не JSON", kind="format") from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("В ответе модели нет текста", kind="format") from exc
        if not isinstance(content, str):
            raise ProviderError("В ответе модели нет текста", kind="format")
        return content

    async def health(self) -> bool:
        try:
            resp = await self._client.get("/models", timeout=self.health_timeout_s)
            resp.raise_for_status()
        except httpx.HTTPError:
            return False
        return True

    async def aclose(self) -> None:
        await self._client.aclose()
