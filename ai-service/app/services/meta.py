"""Блок `meta` ответа: какая модель/алгоритм отработали, сколько заняло, была ли ошибка."""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel

Mode = Literal["llm", "embeddings", "fallback"]


class Meta(BaseModel):
    operation: str
    provider: str
    model: str
    mode: Mode
    cached: bool = False
    latency_ms: int = 0
    prompt_version: str | None = None
    error: str | None = None


class Stopwatch:
    def __init__(self) -> None:
        self._start = time.perf_counter()

    @property
    def ms(self) -> int:
        return int((time.perf_counter() - self._start) * 1000)
