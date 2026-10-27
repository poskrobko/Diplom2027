"""Шлюз/адаптер LLM: остальной код работает только с протоколом LLMProvider."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


class ProviderError(Exception):
    """Ошибка обращения к провайдеру модели (сеть, тайм-аут, HTTP-статус, формат ответа)."""

    def __init__(self, message: str, *, kind: str = "error") -> None:
        super().__init__(message)
        self.kind = kind  # timeout | connect | http | format | error


@runtime_checkable
class LLMProvider(Protocol):
    name: str  # ollama | openai_compatible
    model: str

    async def chat_json(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> str:
        """Запрос со структурированным выводом по JSON-схеме; возвращает текст ответа модели."""
        ...

    async def health(self) -> bool:
        """Доступен ли провайдер и загружена ли модель."""
        ...

    async def aclose(self) -> None: ...
