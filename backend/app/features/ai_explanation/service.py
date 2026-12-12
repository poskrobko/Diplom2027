"""Обоснование подбора текстом LLM (/v1/explain). Решение принимают методы — модель только излагает
факты из входа. Ответ ИИ-сервиса кэшируется в run_explanations; если сервис недоступен, возвращается
шаблонное обоснование запуска (без кэширования — при следующем запросе будет новая попытка).
"""

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, AIServiceError
from app.features.registry import method_name
from app.models import City, User
from app.models.diploma import RunExplanation
from app.services.profiles import snapshot_to_input
from app.services.recommendation import build_run_response, get_user_run

TOP = 3
IMPORTANT_WEIGHT = 4


def _payload(run_view, profile, criteria_names: dict[str, str]) -> dict[str, Any]:
    c = profile.constraints
    excluded = Counter(e.reason_text for e in run_view.excluded)
    return {
        "method": run_view.method,
        "method_name": method_name(run_view.method),
        "top": [
            {
                "id": r.city.id,
                "name": r.city.name,
                "country": r.city.country.name,
                "rank": r.rank,
                "score": round(r.score, 2),
                "strengths": r.strengths,
                "weaknesses": r.weaknesses,
            }
            for r in run_view.results[:TOP]
        ],
        "excluded": [{"reason": text, "count": n} for text, n in excluded.most_common()],
        "profile": {
            "month": c.month,
            "nights": c.nights,
            "adults": c.adults,
            "children": c.children,
            "budget_byn": c.budget_byn,
            "visa_free_only": c.visa_free_only,
            "max_flight_hours": c.max_flight_hours,
            "preferred_climate": c.preferred_climate,
            "important_criteria": [
                criteria_names.get(code, code) for code, w in profile.city_weights().items() if w >= IMPORTANT_WEIGHT
            ],
        },
        "template": run_view.explanation,
    }


async def explanation(session: AsyncSession, ai: AIClient, user: User, run_id: int) -> dict[str, Any]:
    run = await get_user_run(session, user, run_id)
    cached = await session.get(RunExplanation, run_id)
    if cached is not None:
        return {"text": cached.text, "mode": cached.mode, "generated_at": cached.created_at.isoformat()}
    run_view = await build_run_response(session, run_id, user)
    if not run_view.results:  # нечего обосновывать — шаблон о причинах исключения
        return {"text": run_view.explanation, "mode": "template", "generated_at": datetime.now(UTC).isoformat()}
    profile = snapshot_to_input(run.profile_snapshot)
    names = {c.code: c.name for c in run_view.criteria}
    try:
        payload = _payload(run_view, profile, names)
        # Все города справочника: упоминание в тексте любого города не из входа — выдуманный факт.
        payload["known_cities"] = list((await session.scalars(select(City.name).order_by(City.name))).all())[:500]
        resp = await ai.explain(payload, user_id=user.id)
        text = str(resp["text"]).strip()
        if not text:
            raise ValueError("пустой текст")
    except (AIServiceError, KeyError, TypeError, ValueError):
        return {"text": run_view.explanation, "mode": "template", "generated_at": datetime.now(UTC).isoformat()}
    meta = resp.get("meta") or {}
    # Режим — из ответа (llm | template), иначе из meta.mode (llm | fallback).
    mode = "llm" if (resp.get("mode") or meta.get("mode") or "llm") == "llm" else "template"
    record = RunExplanation(run_id=run_id, text=text, mode=mode, model=meta.get("model") if mode == "llm" else None)
    session.add(record)
    await session.commit()
    await session.refresh(record)
    return {"text": record.text, "mode": record.mode, "generated_at": record.created_at.isoformat()}
