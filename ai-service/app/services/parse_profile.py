"""Разбор свободного текста в черновик профиля.

LLM (структурированный вывод по JSON-схеме) → проверка формы Pydantic → постобработка
(обрезка диапазонов, неизвестные коды, проверка обоснованности) → при невалидном ответе
одна повторная попытка с описанием ошибки → при неудаче резервный разбор по ключевым словам.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import date

from pydantic import ValidationError

from app.fallback.keyword_parser import has_foreign_budget
from app.fallback.keyword_parser import parse_text as keyword_parse
from app.llm.base import LLMProvider, ProviderError
from app.prompts import Prompt, load_prompt
from app.reference import Reference
from app.resilience.breaker import BreakerState, CircuitBreaker, CircuitOpenError
from app.resilience.cache import LRUCache, sha256_text
from app.services.meta import Meta, Stopwatch
from app.services.profile_schema import (
    Allowed,
    LLMRawProfile,
    ProfileDraft,
    build_llm_schema,
    finalize,
    summary_notes,
)

log = logging.getLogger("ai_service.parse")

PROMPT_NAME = "parse_profile"
PROMPT_VERSION = 1
# Критерий «Соответствие интересам» вычисляет сам сервис — модели он не предлагается.
LLM_EXCLUDED_CRITERION = "interests_match"


@dataclass(frozen=True)
class RefItem:
    code: str
    name: str


@dataclass
class ParseOutcome:
    draft: ProfileDraft
    recognized: list[str]
    notes: list[str]
    meta: Meta

    def to_dict(self) -> dict:
        return {
            "draft": self.draft.model_dump(),
            "recognized": self.recognized,
            "notes": self.notes,
            "meta": self.meta.model_dump(),
        }


class InvalidAnswerError(Exception):
    pass


def normalize_for_cache(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


class ParseProfileService:
    def __init__(
        self,
        llm: LLMProvider,
        breaker: CircuitBreaker,
        cache: LRUCache[ParseOutcome],
        semaphore: asyncio.Semaphore,
        reference: Reference,
        timeout_s: float = 60.0,
        prompt: Prompt | None = None,
        hybrid: bool = True,
    ) -> None:
        self.llm = llm
        self.breaker = breaker
        self.cache = cache
        self.semaphore = semaphore
        self.reference = reference
        self.timeout_s = timeout_s
        self.prompt = prompt or load_prompt(PROMPT_NAME, PROMPT_VERSION)
        self.hybrid = hybrid  # дополнять пропуски LLM результатами разбора по правилам

    # ---------- справочники ----------

    def _allowed(
        self,
        city: list[RefItem] | None,
        hotel: list[RefItem] | None,
        categories: list[RefItem] | None,
        amenities: list[RefItem] | None,
    ) -> tuple[Allowed, dict[str, list[RefItem]]]:
        ref = self.reference
        lists = {
            "city": city or [RefItem(c.code, c.name) for c in ref.city_criteria],
            "hotel": hotel or [RefItem(c.code, c.name) for c in ref.hotel_criteria],
            "categories": categories or [RefItem(c.code, c.name) for c in ref.categories],
            "amenities": amenities or [RefItem(c.code, c.name) for c in ref.amenities],
        }
        allowed = Allowed(
            city=[i.code for i in lists["city"]],
            hotel=[i.code for i in lists["hotel"]],
            categories=[i.code for i in lists["categories"]],
            amenities=[i.code for i in lists["amenities"]],
            criteria_names={i.code: i.name for i in (*lists["city"], *lists["hotel"])},
            category_names={i.code: i.name for i in lists["categories"]},
        )
        return allowed, lists

    def _messages(self, text: str, today: date, lists: dict[str, list[RefItem]]) -> list[dict[str, str]]:
        def fmt(items: list[RefItem]) -> str:
            return "\n".join(f"- {i.code} — {i.name}" for i in items)

        system = self.prompt.render(
            today=today.isoformat(),
            city_criteria=fmt([i for i in lists["city"] if i.code != LLM_EXCLUDED_CRITERION]),
            hotel_criteria=fmt(lists["hotel"]),
            categories=fmt(lists["categories"]),
            amenities=fmt(lists["amenities"]),
        )
        return [{"role": "system", "content": system}, {"role": "user", "content": f"Текст туриста: {text}"}]

    # ---------- основной сценарий ----------

    async def parse(
        self,
        text: str,
        today: date | None = None,
        city: list[RefItem] | None = None,
        hotel: list[RefItem] | None = None,
        categories: list[RefItem] | None = None,
        amenities: list[RefItem] | None = None,
        *,
        use_llm: bool = True,
        hybrid: bool | None = None,
    ) -> ParseOutcome:
        watch = Stopwatch()
        today = today or date.today()
        allowed, lists = self._allowed(city, hotel, categories, amenities)
        use_hybrid = self.hybrid if hybrid is None else hybrid
        key = sha256_text(
            json.dumps(
                {
                    "p": self.prompt.version_id,
                    "m": f"{self.llm.name}:{self.llm.model}",
                    "h": use_hybrid,
                    "t": normalize_for_cache(text),
                    "d": today.isoformat(),
                    "c": [allowed.city, allowed.hotel, allowed.categories, allowed.amenities],
                },
                ensure_ascii=False,
            )
        )

        error: str | None = None
        if use_llm:
            cached = self.cache.get(key)
            if cached is not None:
                meta = cached.meta.model_copy(update={"cached": True, "latency_ms": watch.ms})
                return ParseOutcome(cached.draft, list(cached.recognized), list(cached.notes), meta)
            try:
                outcome = await self._parse_llm(text, today, allowed, lists, watch, use_hybrid)
                self.cache.set(key, outcome)
                return outcome
            except CircuitOpenError:
                error = "Языковая модель временно отключена после серии ошибок"
            except (ProviderError, TimeoutError) as exc:
                error = str(exc) if isinstance(exc, ProviderError) else "Тайм-аут обращения к языковой модели"
            except InvalidAnswerError as exc:
                error = f"Ответ модели не прошёл проверку: {exc}"
            log.warning("Разбор текста: переход на резервный алгоритм (%s)", error)
        else:
            error = "Режим резервного разбора"
        return self._parse_fallback(text, today, allowed, watch, error)

    async def _parse_llm(
        self,
        text: str,
        today: date,
        allowed: Allowed,
        lists: dict[str, list[RefItem]],
        watch: Stopwatch,
        hybrid: bool,
    ) -> ParseOutcome:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout_s
        llm_city = [c for c in allowed.city if c != LLM_EXCLUDED_CRITERION]
        schema = build_llm_schema(llm_city, allowed.hotel, allowed.categories, allowed.amenities)
        messages = self._messages(text, today, lists)

        if self.breaker.state is BreakerState.OPEN:
            # Не ждём семафор, если выключатель всё равно не пропустит запрос.
            raise CircuitOpenError(self.breaker.name)
        try:
            await asyncio.wait_for(self.semaphore.acquire(), timeout=self.timeout_s)
        except TimeoutError as exc:
            raise ProviderError("Языковая модель занята другим запросом", kind="busy") from exc
        try:
            last_error = ""
            for _attempt in range(2):
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise TimeoutError
                content = await self.breaker.call(
                    lambda r=remaining, m=messages: asyncio.wait_for(self.llm.chat_json(m, schema), timeout=r)
                )
                try:
                    raw = LLMRawProfile.model_validate(json.loads(content))
                except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                    last_error = _short_error(exc)
                    messages = [
                        *messages,
                        {"role": "assistant", "content": content[:2000]},
                        {
                            "role": "user",
                            "content": (
                                f"Ответ невалиден: {last_error}. Верни только один JSON-объект строго "
                                "по схеме, без пояснений."
                            ),
                        },
                    ]
                    continue
                supplemented: list[str] = []
                if hybrid:
                    rules = keyword_parse(text, today).raw
                    raw, supplemented = supplement_with_rules(raw, rules)
                    # Модель ошибается в умножении на курс, поэтому суммы в $ и € пересчитывают правила.
                    if rules.get("budget_byn") is not None and has_foreign_budget(text.lower()):
                        raw = raw.model_copy(update={"budget_byn": rules["budget_byn"]})
                result = finalize(raw, allowed, text, grounding=True)
                notes = summary_notes(result.draft, allowed) + result.notes
                if supplemented:
                    labels = [_supplement_label(p, allowed) for p in supplemented]
                    notes.append("Дополнено разбором по ключевым словам: " + ", ".join(labels))
                meta = Meta(
                    operation="parse_profile",
                    provider=self.llm.name,
                    model=self.llm.model,
                    mode="llm",
                    latency_ms=watch.ms,
                    prompt_version=self.prompt.version_id,
                    error=None if _attempt == 0 else f"Повторная попытка после ошибки: {last_error}",
                )
                return ParseOutcome(result.draft, result.recognized, notes, meta)
            raise InvalidAnswerError(last_error)
        finally:
            self.semaphore.release()

    def _parse_fallback(
        self, text: str, today: date, allowed: Allowed, watch: Stopwatch, error: str | None
    ) -> ParseOutcome:
        parsed = keyword_parse(text, today)
        raw = LLMRawProfile.model_validate(parsed.raw)
        result = finalize(raw, allowed, text, grounding=False)
        if not result.draft.constraints.budget_byn:
            parsed.notes.append("Бюджет не указан")
        meta = Meta(
            operation="parse_profile",
            provider=self.llm.name,
            model=self.llm.model,
            mode="fallback",
            latency_ms=watch.ms,
            prompt_version=self.prompt.version_id,
            error=error,
        )
        return ParseOutcome(result.draft, result.recognized, parsed.notes + result.notes, meta)


_SCALARS = (
    "month", "nights", "adults", "children", "budget_byn", "visa_free_only",
    "max_flight_hours", "preferred_climate", "min_stars",
)


# Подписи полей для заметок пользователю (вместо технических путей вида «interest_categories.museum»).
_FIELD_LABELS = {
    "month": "месяц поездки", "nights": "количество ночей", "adults": "взрослые", "children": "дети",
    "budget_byn": "бюджет", "visa_free_only": "без визы", "max_flight_hours": "длительность перелёта",
    "preferred_climate": "климат", "min_stars": "звёздность отеля", "interests_text": "интересы",
}


def _supplement_label(path: str, allowed: Allowed) -> str:
    group, _, code = path.partition(".")
    if group == "interest_categories":
        return "категория «" + allowed.category_names.get(code, code) + "»"
    if group == "city_weights":
        return "важность «" + allowed.criteria_names.get(code, code) + "»"
    if group == "hotel_weights":
        return "важность для отеля «" + allowed.criteria_names.get(code, code) + "»"
    if group == "amenities":
        return "удобство отеля"
    return _FIELD_LABELS.get(path, path)


def supplement_with_rules(raw: LLMRawProfile, rules: dict) -> tuple[LLMRawProfile, list[str]]:
    """Гибридный разбор: значения, пропущенные моделью, берутся из разбора по правилам.

    Правила точны (берут значения только из явных фрагментов текста), но имеют меньшую полноту;
    модель лучше понимает перефразирования, но часто опускает веса и категории.
    Значения, указанные моделью, не перезаписываются.
    """
    data = raw.model_dump()
    added: list[str] = []
    for key in _SCALARS:
        if data.get(key) in (None, "") and rules.get(key) is not None:
            data[key] = rules[key]
            added.append(key)
    for key in ("city_weights", "hotel_weights"):
        merged = {k: v for k, v in (data.get(key) or {}).items() if v is not None}
        for code, w in (rules.get(key) or {}).items():
            if code not in merged:
                merged[code] = w
                added.append(f"{key}.{code}")
        data[key] = merged
    for key in ("interest_categories", "amenities"):
        current = list(data.get(key) or [])
        for code in rules.get(key) or []:
            if code not in current:
                current.append(code)
                added.append(f"{key}.{code}")
        data[key] = current
    if not data.get("interests_text") and rules.get("interests_text"):
        data["interests_text"] = rules["interests_text"]
        added.append("interests_text")
    return LLMRawProfile.model_validate(data), added


def _short_error(exc: Exception) -> str:
    if isinstance(exc, json.JSONDecodeError):
        return "ответ не является корректным JSON"
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first.get("loc", ())) or "объект"
        return f"поле «{loc}» имеет неверный тип"
    return str(exc)[:200]
