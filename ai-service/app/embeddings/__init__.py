"""Провайдеры эмбеддингов и фабрика по настройкам."""

from __future__ import annotations

from app.config import Settings
from app.embeddings.base import EmbeddingProvider, l2_normalize
from app.embeddings.ollama import OllamaEmbeddingProvider

__all__ = ["EmbeddingProvider", "OllamaEmbeddingProvider", "build_embedding_provider", "l2_normalize"]


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    return OllamaEmbeddingProvider(
        base_url=settings.ollama_url,
        model=settings.embed_model,
        timeout_s=settings.embed_timeout_s,
        batch_size=settings.embed_batch_size,
        health_timeout_s=settings.health_timeout_s,
    )
