"""Клиент Nominatim: User-Agent проекта, не чаще 1 запроса в секунду, кэш 24 ч, тайм-аут 10 с.

Правила использования Nominatim требуют осмысленный User-Agent и не более 1 запроса в секунду;
повторные одинаковые запросы обслуживаются из кэша в памяти процесса.
"""

import asyncio
import time
from typing import Any

import httpx

BASE_URL = "https://nominatim.openstreetmap.org"
# Значение заголовка содержит кириллицу — передаётся байтами UTF-8 (httpx по умолчанию требует ASCII).
USER_AGENT = "TourPodbor/1.0 (учебный проект БГУИР)".encode()
TIMEOUT_S = 10.0
MIN_INTERVAL_S = 1.0
CACHE_TTL_S = 24 * 3600
CACHE_SIZE = 500
LIMIT = 8


class OSMUnavailable(Exception):
    pass


class OSMClient:
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        min_interval: float = MIN_INTERVAL_S,
        ttl: float = CACHE_TTL_S,
    ):
        self._http = httpx.AsyncClient(
            base_url=BASE_URL, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S, transport=transport
        )
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._min_interval = min_interval
        self._ttl = ttl
        self._cache: dict[tuple, tuple[float, list[dict[str, Any]]]] = {}
        self.requests = 0  # число реальных обращений к Nominatim (для проверки кэша и лимита)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def search(self, query: str, viewbox: tuple[float, float, float, float] | None = None) -> list[dict]:
        key = (query.strip().lower(), viewbox)
        cached = self._cache.get(key)
        if cached is not None and cached[0] > time.monotonic():
            return cached[1]
        params: dict[str, Any] = {
            "q": query,
            "format": "jsonv2",
            "extratags": 1,
            "accept-language": "ru",
            "limit": LIMIT,
        }
        if viewbox is not None:
            params["viewbox"] = ",".join(f"{v:.4f}" for v in viewbox)
        async with self._lock:  # последовательные запросы с интервалом не менее 1 с
            wait = self._min_interval - (time.monotonic() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                resp = await self._http.get("/search", params=params)
            except httpx.HTTPError as exc:
                raise OSMUnavailable(type(exc).__name__) from exc
            finally:
                self._last = time.monotonic()
                self.requests += 1
        if resp.status_code != 200:
            raise OSMUnavailable(f"HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError as exc:
            raise OSMUnavailable("некорректный JSON") from exc
        if not isinstance(data, list):
            raise OSMUnavailable("неожиданный формат ответа")
        if len(self._cache) >= CACHE_SIZE:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = (time.monotonic() + self._ttl, data)
        return data
