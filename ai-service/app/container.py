"""Сборка зависимостей сервиса (провайдеры, выключатели, кэши, сервисы)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.config import Settings, resolve_features
from app.embeddings import EmbeddingProvider, build_embedding_provider
from app.features.explain.service import ExplainOutcome, ExplainService
from app.llm import LLMProvider, build_llm_provider
from app.methods.registry import load_methods
from app.reference import Reference, load_reference
from app.resilience.breaker import CircuitBreaker
from app.resilience.cache import LRUCache
from app.services.embedding import EmbeddingService
from app.services.matching import MatchingService
from app.services.parse_profile import ParseOutcome, ParseProfileService


@dataclass
class Container:
    settings: Settings
    features: dict[str, bool]
    reference: Reference
    llm: LLMProvider
    embedder: EmbeddingProvider
    llm_breaker: CircuitBreaker
    embed_breaker: CircuitBreaker
    parse_service: ParseProfileService
    embedding_service: EmbeddingService
    matching_service: MatchingService
    explain_service: ExplainService

    async def aclose(self) -> None:
        await self.llm.aclose()
        await self.embedder.aclose()


def build_container(
    settings: Settings,
    llm: LLMProvider | None = None,
    embedder: EmbeddingProvider | None = None,
    features: dict[str, bool] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> Container:
    features = features if features is not None else resolve_features(settings.edition, settings.shared_dir)
    load_methods(features)
    reference = load_reference(settings.shared_dir)
    llm = llm or build_llm_provider(settings)
    embedder = embedder or build_embedding_provider(settings)
    llm_breaker = CircuitBreaker("llm", settings.breaker_failure_threshold, settings.breaker_recovery_s, clock)
    embed_breaker = CircuitBreaker(
        "embeddings", settings.breaker_failure_threshold, settings.breaker_recovery_s, clock
    )
    # Один семафор на все обращения к LLM (разбор текста и обоснование): не более N запросов одновременно.
    llm_semaphore = asyncio.Semaphore(settings.llm_max_concurrency)
    parse_service = ParseProfileService(
        llm=llm,
        breaker=llm_breaker,
        cache=LRUCache[ParseOutcome](settings.parse_cache_size, settings.parse_cache_ttl_s, clock),
        semaphore=llm_semaphore,
        reference=reference,
        timeout_s=settings.llm_timeout_s,
        hybrid=settings.parse_hybrid,
    )
    embedding_service = EmbeddingService(
        provider=embedder,
        breaker=embed_breaker,
        cache=LRUCache[np.ndarray](settings.embed_cache_size, None, clock),
        timeout_s=settings.embed_timeout_s,
    )
    return Container(
        settings=settings,
        features=features,
        reference=reference,
        llm=llm,
        embedder=embedder,
        llm_breaker=llm_breaker,
        embed_breaker=embed_breaker,
        parse_service=parse_service,
        embedding_service=embedding_service,
        matching_service=MatchingService(embedding_service),
        explain_service=ExplainService(
            llm=llm,
            breaker=llm_breaker,
            cache=LRUCache[ExplainOutcome](settings.explain_cache_size, settings.explain_cache_ttl_s, clock),
            semaphore=llm_semaphore,
            timeout_s=settings.llm_timeout_s,
        ),
    )
