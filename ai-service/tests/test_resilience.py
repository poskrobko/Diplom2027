"""Автоматический выключатель и кэш LRU + TTL."""

from __future__ import annotations

import pytest

from app.resilience.breaker import BreakerState, CircuitBreaker, CircuitOpenError
from app.resilience.cache import LRUCache, sha256_text


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


async def _fail() -> None:
    raise RuntimeError("сбой")


async def _ok() -> str:
    return "ok"


async def test_breaker_opens_after_three_failures() -> None:
    clock = Clock()
    b = CircuitBreaker("t", failure_threshold=3, recovery_s=30, clock=clock)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await b.call(_fail)
    assert b.state is BreakerState.CLOSED
    with pytest.raises(RuntimeError):
        await b.call(_fail)
    assert b.state is BreakerState.OPEN
    # Пока открыт — запрос сразу отклоняется, функция не вызывается.
    called = False

    async def probe() -> None:
        nonlocal called
        called = True

    with pytest.raises(CircuitOpenError):
        await b.call(probe)
    assert called is False


async def test_breaker_half_open_trial_success_closes() -> None:
    clock = Clock()
    b = CircuitBreaker("t", 3, 30, clock)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await b.call(_fail)
    clock.t = 29.9
    assert b.state is BreakerState.OPEN
    clock.t = 30.0
    assert b.state is BreakerState.HALF_OPEN
    assert await b.call(_ok) == "ok"
    assert b.state is BreakerState.CLOSED
    assert b.failures == 0


async def test_breaker_half_open_trial_failure_reopens() -> None:
    clock = Clock()
    b = CircuitBreaker("t", 3, 30, clock)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await b.call(_fail)
    clock.t = 31
    with pytest.raises(RuntimeError):
        await b.call(_fail)
    assert b.state is BreakerState.OPEN
    clock.t = 45
    assert b.state is BreakerState.OPEN  # отсчёт 30 с заново
    clock.t = 61
    assert b.state is BreakerState.HALF_OPEN


def test_breaker_single_trial_in_half_open() -> None:
    clock = Clock()
    b = CircuitBreaker("t", 1, 10, clock)
    b.record_failure()
    clock.t = 10
    assert b.allow_request() is True  # пробный запрос
    assert b.allow_request() is False  # второй параллельный — нет


async def test_breaker_success_resets_counter() -> None:
    b = CircuitBreaker("t", 3, 30, Clock())
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await b.call(_fail)
    await b.call(_ok)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await b.call(_fail)
    assert b.state is BreakerState.CLOSED


def test_lru_eviction_order() -> None:
    c: LRUCache[int] = LRUCache(2)
    c.set("a", 1)
    c.set("b", 2)
    assert c.get("a") == 1  # «a» становится самым свежим
    c.set("c", 3)
    assert c.get("b") is None
    assert c.get("a") == 1 and c.get("c") == 3
    assert len(c) == 2


def test_lru_ttl_expiry() -> None:
    clock = Clock()
    c: LRUCache[str] = LRUCache(10, ttl_s=3600, clock=clock)
    c.set("k", "v")
    clock.t = 3599
    assert c.get("k") == "v"
    clock.t = 3601
    assert c.get("k") is None
    assert c.hits == 1 and c.misses == 1


def test_sha256_text() -> None:
    assert sha256_text("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
