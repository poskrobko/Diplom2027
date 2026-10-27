"""Векторизация текстов: кэш LRU по SHA-256 текста + выключатель + тайм-аут."""

from __future__ import annotations

import asyncio

import numpy as np

from app.embeddings.base import EmbeddingProvider
from app.llm.base import ProviderError
from app.resilience.breaker import CircuitBreaker, CircuitOpenError
from app.resilience.cache import LRUCache, sha256_text


class EmbeddingsUnavailable(Exception):
    """Модель эмбеддингов недоступна (ошибка, тайм-аут или разомкнутый выключатель)."""


class EmbeddingService:
    def __init__(
        self,
        provider: EmbeddingProvider,
        breaker: CircuitBreaker,
        cache: LRUCache[np.ndarray],
        timeout_s: float = 30.0,
    ) -> None:
        self.provider = provider
        self.breaker = breaker
        self.cache = cache
        self.timeout_s = timeout_s
        self.dim: int | None = None

    def _key(self, text: str) -> str:
        return sha256_text(f"{self.provider.model}\n{text}")

    async def embed(self, texts: list[str]) -> tuple[np.ndarray, bool]:
        """Векторы (L2-нормализованные) и признак «всё взято из кэша»."""
        result: list[np.ndarray | None] = [self.cache.get(self._key(t)) for t in texts]
        missing = [i for i, v in enumerate(result) if v is None]
        if missing:
            # Повторяющиеся тексты внутри запроса векторизуем один раз.
            unique = list(dict.fromkeys(texts[i] for i in missing))
            try:
                vectors = await self.breaker.call(
                    lambda: asyncio.wait_for(self.provider.embed(unique), timeout=self.timeout_s)
                )
            except CircuitOpenError as exc:
                raise EmbeddingsUnavailable("выключатель разомкнут после серии ошибок") from exc
            except ProviderError as exc:
                raise EmbeddingsUnavailable(str(exc)) from exc
            except TimeoutError as exc:
                raise EmbeddingsUnavailable("тайм-аут обращения к модели эмбеддингов") from exc
            by_text = {}
            for text, vec in zip(unique, vectors, strict=True):
                vec = np.asarray(vec, dtype=np.float32)
                self.cache.set(self._key(text), vec)
                by_text[text] = vec
            for i in missing:
                result[i] = by_text[texts[i]]
        if not texts:
            return np.zeros((0, self.dim or 0), dtype=np.float32), True
        matrix = np.vstack([np.asarray(v, dtype=np.float32) for v in result])  # type: ignore[arg-type]
        self.dim = int(matrix.shape[1])
        return matrix, not missing
