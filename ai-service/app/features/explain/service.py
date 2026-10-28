"""Обоснование подборки языковой моделью с проверкой фактов (08-diploma.md §5).

Факты из входа → промпт explain_v1 → LLM (структурированный вывод {"text": ...}) → проверка:
названия городов и числа в тексте ⊂ входных, лидер назван, 3–9 предложений, русский язык →
при нарушении одна повторная попытка с перечнем нарушений → при неудаче шаблонное обоснование.
Паттерны те же, что в разборе текста: выключатель, семафор (общий на LLM), кэш, тайм-аут, meta.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass

from app.features.explain.facts import facts_text, template_text
from app.features.explain.grounding import (
    GAZETTEER,
    Facts,
    capitalized_windows,
    check_text,
    city_aliases,
    extract_numbers,
    name_key,
)
from app.features.explain.schemas import ExplainRequest
from app.llm.base import LLMProvider, ProviderError
from app.prompts import Prompt, load_prompt
from app.resilience.breaker import BreakerState, CircuitBreaker, CircuitOpenError
from app.resilience.cache import LRUCache, sha256_text
from app.services.meta import Meta, Stopwatch

log = logging.getLogger("ai_service.explain")

PROMPT_NAME = "explain"
PROMPT_VERSION = 1
OPERATION = "explain"
LLM_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}


@dataclass
class ExplainOutcome:
    text: str
    mode: str  # llm | template
    meta: Meta

    def to_dict(self) -> dict:
        return {"text": self.text, "mode": self.mode, "meta": self.meta.model_dump()}


class InvalidExplanationError(Exception):
    pass


def _numbers_in(obj: object) -> list[float]:
    out: list[float] = []
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, int | float):
        out.append(float(obj))
    elif isinstance(obj, str):
        out.extend(extract_numbers(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_numbers_in(v))
    elif isinstance(obj, list | tuple):
        for v in obj:
            out.extend(_numbers_in(v))
    return out


def build_facts(req: ExplainRequest, facts: str) -> Facts:
    """Разрешённые города — города входа и любые известные города, упомянутые в самих фактах."""
    allowed = [c.name for c in req.cities]
    for e in req.excluded:
        allowed.extend(e.cities)
    windows: dict[int, set[tuple[str, ...]]] = {}
    for name in [*GAZETTEER, *req.known_cities]:
        for alias in city_aliases(name):
            key = name_key(alias)
            if not key:
                continue
            if len(key) not in windows:
                windows[len(key)] = capitalized_windows(facts, len(key))
            if key in windows[len(key)]:
                allowed.append(alias)
    numbers = _numbers_in(req.model_dump()) + extract_numbers(facts)
    leader = min(req.cities, key=lambda c: c.rank).name
    return Facts.build(allowed, numbers, leader, req.known_cities)


class ExplainService:
    def __init__(
        self,
        llm: LLMProvider,
        breaker: CircuitBreaker,
        cache: LRUCache[ExplainOutcome],
        semaphore: asyncio.Semaphore,
        timeout_s: float = 60.0,
        prompt: Prompt | None = None,
    ) -> None:
        self.llm = llm
        self.breaker = breaker
        self.cache = cache
        self.semaphore = semaphore
        self.timeout_s = timeout_s
        self.prompt = prompt or load_prompt(PROMPT_NAME, PROMPT_VERSION)

    def _meta(self, mode: str, watch: Stopwatch, error: str | None = None) -> Meta:
        return Meta(
            operation=OPERATION,
            provider=self.llm.name,
            model=self.llm.model,
            mode=mode,  # type: ignore[arg-type]
            latency_ms=watch.ms,
            prompt_version=self.prompt.version_id,
            error=error,
        )

    async def explain(self, req: ExplainRequest, *, use_llm: bool = True) -> ExplainOutcome:
        watch = Stopwatch()
        facts = facts_text(req)
        key = sha256_text(
            json.dumps(
                {"p": self.prompt.version_id, "m": f"{self.llm.name}:{self.llm.model}", "r": req.model_dump()},
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
        )
        error: str | None = "Режим шаблонного обоснования"
        if use_llm:
            cached = self.cache.get(key)
            if cached is not None:
                meta = cached.meta.model_copy(update={"cached": True, "latency_ms": watch.ms})
                return ExplainOutcome(cached.text, cached.mode, meta)
            try:
                outcome = await self._explain_llm(req, facts, watch)
                self.cache.set(key, outcome)
                return outcome
            except CircuitOpenError:
                error = "Языковая модель временно отключена после серии ошибок"
            except (ProviderError, TimeoutError) as exc:
                error = str(exc) if isinstance(exc, ProviderError) else "Тайм-аут обращения к языковой модели"
            except InvalidExplanationError as exc:
                error = f"Ответ модели не прошёл проверку фактов: {exc}"
            log.warning("Обоснование: переход на шаблон (%s)", error)
        text = (req.template or "").strip() or template_text(req)
        return ExplainOutcome(text, "template", self._meta("fallback", watch, error))

    async def _explain_llm(self, req: ExplainRequest, facts: str, watch: Stopwatch) -> ExplainOutcome:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout_s
        allowed = build_facts(req, facts)
        messages = [
            {"role": "system", "content": self.prompt.render(facts=facts)},
            {"role": "user", "content": "Напиши обоснование подборки для туриста."},
        ]
        if self.breaker.state is BreakerState.OPEN:
            raise CircuitOpenError(self.breaker.name)
        try:
            await asyncio.wait_for(self.semaphore.acquire(), timeout=self.timeout_s)
        except TimeoutError as exc:
            raise ProviderError("Языковая модель занята другим запросом", kind="busy") from exc
        try:
            last_error = ""
            for attempt in range(2):
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise TimeoutError
                content = await self.breaker.call(
                    lambda r=remaining, m=messages: asyncio.wait_for(self.llm.chat_json(m, LLM_SCHEMA), timeout=r)
                )
                try:
                    data = json.loads(content)
                    text = data["text"] if isinstance(data, dict) else None
                    if not isinstance(text, str):
                        raise ValueError("нет строкового поля text")
                    problems = check_text(text, allowed)
                except (json.JSONDecodeError, KeyError, ValueError) as exc:
                    problems = [f"ответ не является JSON вида {{\"text\": ...}} ({str(exc)[:100]})"]
                    text = ""
                if not problems:
                    error = None if attempt == 0 else f"Повторная попытка после ошибки: {last_error}"
                    return ExplainOutcome(" ".join(text.split()), "llm", self._meta("llm", watch, error))
                last_error = "; ".join(problems)
                messages = [
                    *messages,
                    {"role": "assistant", "content": content[:3000]},
                    {
                        "role": "user",
                        "content": (
                            f"Ответ не прошёл проверку: {last_error}. Перепиши обоснование, используя только "
                            "города и числа из фактов. Верни только JSON {\"text\": \"...\"}."
                        ),
                    },
                ]
            raise InvalidExplanationError(last_error)
        finally:
            self.semaphore.release()
