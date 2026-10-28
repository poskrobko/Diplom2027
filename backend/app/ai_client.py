"""Клиент интеллектуального сервиса (docs/contracts/04-ai-service-api.md).

Все обращения к ИИ-сервису идут только через этот модуль: заголовок X-Service-Token, тайм-ауты
на операцию, одна повторная попытка при сбое соединения и запись блока `meta` в ai_call_log.
Пользовательские тексты в журнал не попадают — только метаданные.
"""

import logging
import time
from typing import Any

import httpx
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models import AICallLog

log = logging.getLogger(__name__)

# Тайм-ауты операций, с: у ИИ-сервиса LLM — 60 с, эмбеддинги — 30 с, плюс запас на сеть.
TIMEOUTS: dict[str, float] = {
    "rank": 15.0,
    "embed": 60.0,
    "interest_match": 60.0,
    "attraction_match": 45.0,
    "parse_profile": 75.0,
    # Дипломная редакция (контракт 08).
    "rank_consensus": 20.0,
    "ahp_weights": 15.0,
    "sensitivity": 60.0,
    "route": 30.0,
    "explain": 75.0,
    "profile_learn": 15.0,
}
HEALTH_TIMEOUT = 3.0
CONNECT_TIMEOUT = 3.0
RETRY_STATUSES = {502, 504}


class AIServiceError(Exception):
    """ИИ-сервис недоступен или вернул ошибку."""

    def __init__(self, message: str, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code


class AIClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        retries: int = 1,
    ):
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), transport=transport, headers={"X-Service-Token": token}
        )
        self._session_factory = session_factory
        self._retries = retries

    @classmethod
    def from_settings(cls, settings: Settings, session_factory: async_sessionmaker[AsyncSession] | None):
        return cls(settings.ai_service_url, settings.ai_service_token, session_factory)

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- операции контракта 04 ---

    async def health(self) -> dict[str, Any] | None:
        """Состояние сервиса или None, если он не отвечает (не журналируется)."""
        try:
            resp = await self._http.get("/v1/health", timeout=HEALTH_TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, ValueError):
            return None

    async def rank(
        self,
        method: str,
        criteria: list[dict[str, Any]],
        alternatives: list[dict[str, Any]],
        user_id: int | None = None,
        journal: bool = True,
    ) -> dict[str, Any]:
        """journal=False — без записи в ai_call_log (пересчёт «что если» не должен менять БД)."""
        payload = {"method": method, "criteria": criteria, "alternatives": alternatives}
        return await self._post("/v1/rank", payload, "rank", user_id, journal)

    async def embed(self, items: list[dict[str, str]], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/embed", {"items": items}, "embed", user_id)

    async def match_groups(
        self, query: str, groups: list[dict[str, Any]], top_k: int = 3, user_id: int | None = None
    ) -> dict[str, Any]:
        payload = {"query": query, "top_k": top_k, "groups": groups}
        return await self._post("/v1/match/groups", payload, "interest_match", user_id)

    async def match_items(self, query: str, items: list[dict[str, Any]], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/match/items", {"query": query, "items": items}, "attraction_match", user_id)

    async def parse_profile(
        self,
        text: str,
        today: str,
        criteria: list[dict[str, str]],
        categories: list[dict[str, str]],
        amenities: list[dict[str, str]],
        user_id: int | None = None,
    ) -> dict[str, Any]:
        payload = {"text": text, "today": today, "criteria": criteria, "categories": categories, "amenities": amenities}
        return await self._post("/v1/profile/parse", payload, "parse_profile", user_id)

    # --- операции дипломной редакции (контракт 08) ---

    async def rank_consensus(
        self,
        methods: list[str],
        criteria: list[dict[str, Any]],
        alternatives: list[dict[str, Any]],
        user_id: int | None = None,
    ) -> dict[str, Any]:
        payload = {"methods": methods, "criteria": criteria, "alternatives": alternatives}
        return await self._post("/v1/rank/consensus", payload, "rank_consensus", user_id)

    async def ahp_weights(
        self, matrices: list[dict[str, Any]], hierarchy: dict[str, Any], user_id: int | None = None
    ) -> dict[str, Any]:
        payload = {"matrices": matrices, "hierarchy": hierarchy}
        return await self._post("/v1/ahp/weights", payload, "ahp_weights", user_id)

    async def sensitivity(self, payload: dict[str, Any], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/sensitivity", payload, "sensitivity", user_id)

    async def route(self, payload: dict[str, Any], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/route", payload, "route", user_id)

    async def explain(self, payload: dict[str, Any], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/explain", payload, "explain", user_id)

    async def profile_learn(self, payload: dict[str, Any], user_id: int | None = None) -> dict[str, Any]:
        return await self._post("/v1/profile/learn", payload, "profile_learn", user_id)

    # --- транспорт и журнал ---

    async def _post(
        self, path: str, payload: dict[str, Any], operation: str, user_id: int | None, journal: bool = True
    ) -> dict[str, Any]:
        timeout = httpx.Timeout(TIMEOUTS[operation], connect=CONNECT_TIMEOUT)
        started = time.monotonic()
        error: AIServiceError | None = None
        for attempt in range(self._retries + 1):
            try:
                resp = await self._http.post(path, json=payload, timeout=timeout)
            except (httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                error = AIServiceError(f"Нет соединения с ИИ-сервисом ({type(exc).__name__})")
                continue  # простая повторная попытка
            except httpx.HTTPError as exc:  # тайм-аут чтения и прочее — без повтора
                error = AIServiceError(f"Сбой обращения к ИИ-сервису ({type(exc).__name__})")
                break
            if resp.status_code in RETRY_STATUSES and attempt < self._retries:
                error = AIServiceError(f"ИИ-сервис вернул {resp.status_code}", resp.status_code)
                continue
            if resp.status_code >= 400:
                code = _error_code(resp)
                error = AIServiceError(f"ИИ-сервис вернул {resp.status_code} ({code})", resp.status_code, code)
                break
            try:
                data = resp.json()
            except ValueError:
                error = AIServiceError("ИИ-сервис вернул некорректный JSON", resp.status_code)
                break
            if journal:
                await self._log(
                    operation, data.get("meta") if isinstance(data, dict) else None, _elapsed_ms(started), user_id
                )
            return data
        assert error is not None
        if journal:
            await self._log(operation, None, _elapsed_ms(started), user_id, error=str(error))
        raise error

    async def _log(
        self,
        operation: str,
        meta: dict[str, Any] | None,
        latency_ms: int,
        user_id: int | None,
        error: str | None = None,
    ) -> None:
        if self._session_factory is None:
            return
        meta = meta or {}
        if error is not None:
            status = "error"
        elif meta.get("mode") == "fallback":
            status = "fallback"
        else:
            status = "ok"
        entry = AICallLog(
            user_id=user_id,
            operation=operation,
            provider=meta.get("provider"),
            model=meta.get("model"),
            status=status,
            cached=bool(meta.get("cached", False)),
            latency_ms=int(meta.get("latency_ms") or latency_ms),
            error_text=(error or meta.get("error") or None),
        )
        try:
            async with self._session_factory() as session:
                session.add(entry)
                await session.commit()
        except Exception:  # журнал не должен ломать основную операцию
            log.exception("Не удалось записать ai_call_log")


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _error_code(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("code") or "error")
    except (ValueError, AttributeError):
        return "error"


def get_ai_client(request: Request) -> AIClient:
    """Зависимость FastAPI; в тестах подменяется через dependency_overrides."""
    return request.app.state.ai_client
