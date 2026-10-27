"""Эмбеддинги через Ollama (/api/embed), пакеты не более 64 текстов."""

from __future__ import annotations

import httpx
import numpy as np

from app.embeddings.base import l2_normalize
from app.llm.base import ProviderError
from app.llm.ollama import ollama_has_model, wrap_httpx_error


class OllamaEmbeddingProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float = 30.0,
        batch_size: int = 64,
        health_timeout_s: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.batch_size = batch_size
        self.health_timeout_s = health_timeout_s
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=5.0),
            transport=transport,
        )

    async def _embed_batch(self, texts: list[str]) -> np.ndarray:
        try:
            resp = await self._client.post("/api/embed", json={"model": self.model, "input": texts})
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise wrap_httpx_error(exc) from exc
        except ValueError as exc:
            raise ProviderError("Сервер модели вернул не JSON", kind="format") from exc
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProviderError("Число векторов не совпадает с числом текстов", kind="format")
        try:
            arr = np.asarray(vectors, dtype=np.float32)
        except (TypeError, ValueError) as exc:
            raise ProviderError("Некорректные векторы в ответе модели", kind="format") from exc
        if arr.ndim != 2:
            raise ProviderError("Некорректные векторы в ответе модели", kind="format")
        return arr

    async def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        parts = [
            await self._embed_batch(texts[i : i + self.batch_size])
            for i in range(0, len(texts), self.batch_size)
        ]
        return l2_normalize(np.vstack(parts))

    async def health(self) -> bool:
        return await ollama_has_model(self._client, self.model, self.health_timeout_s)

    async def aclose(self) -> None:
        await self._client.aclose()
