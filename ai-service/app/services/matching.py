"""Семантическое сопоставление интересов: косинусная близость эмбеддингов (NumPy),
при недоступности модели — резервная близость по ключевым словам."""

from __future__ import annotations

import logging
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

from app.embeddings.base import l2_normalize
from app.errors import InputValidationError
from app.fallback.keyword_similarity import keyword_similarities
from app.services.embedding import EmbeddingService, EmbeddingsUnavailable
from app.services.meta import Meta, Stopwatch

log = logging.getLogger("ai_service.match")


@dataclass(frozen=True)
class MatchItem:
    id: Hashable
    vector: Sequence[float] | None
    text: str | None


@dataclass
class SimilarityResult:
    similarities: list[float]
    mode: str  # embeddings | fallback
    meta: Meta


def cosine_similarities(query: np.ndarray, vectors: np.ndarray) -> np.ndarray:
    """max(0, cos) для каждого вектора; векторы и запрос нормализуются."""
    if vectors.size == 0:
        return np.zeros(0)
    q = l2_normalize(query)
    v = l2_normalize(vectors)
    return np.clip(v @ q, 0.0, 1.0)


def top_k_mean(similarities: Sequence[float], k: int) -> float:
    if not similarities:
        return 0.0
    best = sorted(similarities, reverse=True)[:k]
    return float(np.mean(best))


class MatchingService:
    def __init__(self, embeddings: EmbeddingService) -> None:
        self.embeddings = embeddings

    def _meta(self, operation: str, mode: str, watch: Stopwatch, cached: bool, error: str | None) -> Meta:
        provider = self.embeddings.provider
        return Meta(
            operation=operation,
            provider=provider.name,
            model=provider.model,
            mode=mode,  # type: ignore[arg-type]
            cached=cached,
            latency_ms=watch.ms,
            error=error,
        )

    async def similarities(self, query: str, items: list[MatchItem], operation: str) -> SimilarityResult:
        watch = Stopwatch()
        for it in items:
            if it.vector is None and not (it.text and it.text.strip()):
                raise InputValidationError(f"У элемента {it.id} нет ни вектора, ни текста")
        try:
            sims, cached = await self._embedding_similarities(query, items)
            return SimilarityResult(sims, "embeddings", self._meta(operation, "embeddings", watch, cached, None))
        except EmbeddingsUnavailable as exc:
            log.warning("Сопоставление: переход на резервный алгоритм (%s)", exc)
            sims = keyword_similarities(query, [it.text for it in items])
            meta = self._meta(operation, "fallback", watch, False, f"Эмбеддинги недоступны: {exc}")
            return SimilarityResult(sims, "fallback", meta)

    async def _embedding_similarities(self, query: str, items: list[MatchItem]) -> tuple[list[float], bool]:
        to_embed = [query] + [it.text or "" for it in items if it.vector is None]
        vectors, cached = await self.embeddings.embed(to_embed)
        q = vectors[0]
        dim = q.shape[0]
        on_the_fly = iter(vectors[1:])
        rows: list[np.ndarray] = []
        for it in items:
            if it.vector is not None:
                vec = np.asarray(it.vector, dtype=np.float32)
                if vec.shape != (dim,):
                    raise InputValidationError(
                        f"Размерность вектора элемента {it.id} ({vec.size}) не совпадает с моделью ({dim})"
                    )
                if not np.all(np.isfinite(vec)):
                    raise InputValidationError(f"Вектор элемента {it.id} содержит нечисловые значения")
                rows.append(vec)
            else:
                rows.append(next(on_the_fly))
        if not rows:
            return [], cached
        sims = cosine_similarities(q, np.vstack(rows))
        return [round(float(s), 4) for s in sims], cached

    async def match_items(self, query: str, items: list[MatchItem]) -> dict:
        res = await self.similarities(query, items, "match_items")
        return {
            "scores": [{"id": it.id, "similarity": s} for it, s in zip(items, res.similarities, strict=True)],
            "mode": res.mode,
            "meta": res.meta.model_dump(),
        }

    async def match_groups(self, query: str, groups: list[tuple[Hashable, list[MatchItem]]], top_k: int) -> dict:
        flat = [it for _, items in groups for it in items]
        res = await self.similarities(query, flat, "match_groups")
        scores = []
        pos = 0
        for group_id, items in groups:
            sims = res.similarities[pos : pos + len(items)]
            pos += len(items)
            ranked = sorted(zip(items, sims, strict=True), key=lambda p: -p[1])[:top_k]
            scores.append(
                {
                    "id": group_id,
                    "score": round(top_k_mean(sims, top_k), 4),
                    "top_items": [{"id": it.id, "similarity": s} for it, s in ranked],
                }
            )
        return {"scores": scores, "mode": res.mode, "meta": res.meta.model_dump()}
