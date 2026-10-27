"""Провайдеры LLM и фабрика по настройкам."""

from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMProvider, ProviderError
from app.llm.ollama import OllamaProvider
from app.llm.openai_compatible import OpenAICompatibleProvider

__all__ = ["LLMProvider", "OllamaProvider", "OpenAICompatibleProvider", "ProviderError", "build_llm_provider"]


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key.get_secret_value(),
            timeout_s=settings.llm_timeout_s,
            health_timeout_s=settings.health_timeout_s,
        )
    return OllamaProvider(
        base_url=settings.ollama_url,
        model=settings.llm_model,
        timeout_s=settings.llm_timeout_s,
        health_timeout_s=settings.health_timeout_s,
    )
