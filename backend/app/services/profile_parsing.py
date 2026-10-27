"""Черновик профиля из свободного текста (ИИ-сервис) с дополнением значениями по умолчанию.

ИИ-сервис возвращает только распознанные поля; сервер приводит значения к допустимым диапазонам,
отбрасывает неизвестные коды и подставляет умолчания из shared/reference.json (profile_defaults).
Черновик не сохраняется: пользователь проверяет его и сохраняет сам («человек в контуре»).
"""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, AIServiceError
from app.errors import ai_unavailable
from app.models import Amenity, AttractionCategory, Criterion
from app.schemas.profiles import ParseResult, ProfileInput
from app.services.formatting import MONTHS_NOMINATIVE
from app.shared_data import amenity_codes, category_codes, city_criteria, hotel_criteria, profile_defaults

DRAFT_NAME = "Профиль из описания"
WARNING_FALLBACK = "Языковая модель недоступна, использован упрощённый разбор по ключевым словам"
CLIMATES = {"hot", "warm", "mild", "cool"}


def _int_in(value: Any, low: int, high: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    value = round(value)
    return value if low <= value <= high else None


def _float_in(value: Any, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if low <= value <= high else None


def _weights(raw: Any, codes: list[str], default: int) -> tuple[dict[str, int], set[str]]:
    raw = raw if isinstance(raw, dict) else {}
    result, recognized = {}, set()
    for code in codes:
        value = _int_in(raw.get(code), 0, 5)
        if value is None:
            result[code] = default
        else:
            result[code] = value
            recognized.add(code)
    if not any(result.values()):  # модель обнулила всё — возвращаем умолчания
        result = dict.fromkeys(codes, default)
    return result, recognized


def next_month(today: date) -> int:
    return today.month % 12 + 1


def complete_draft(raw: dict[str, Any], today: date) -> tuple[ProfileInput, set[str], list[str]]:
    """Дополняет черновик умолчаниями; возвращает профиль, реально распознанные пути и пояснения."""
    defaults = profile_defaults()
    notes: list[str] = []
    recognized: set[str] = set()
    cons = raw.get("constraints") if isinstance(raw.get("constraints"), dict) else {}

    def take(key: str, value: Any, default: Any) -> Any:
        if value is None:
            return default
        recognized.add(f"constraints.{key}")
        return value

    month = _int_in(cons.get("month"), 1, 12)
    if month is None:
        month = next_month(today)
        notes.append(f"Месяц не указан — подставлен {MONTHS_NOMINATIVE[month - 1]}, проверьте")
    else:
        recognized.add("constraints.month")
    climate = cons.get("preferred_climate") if cons.get("preferred_climate") in CLIMATES else None
    visa = cons.get("visa_free_only") if isinstance(cons.get("visa_free_only"), bool) else None
    budget = _float_in(cons.get("budget_usd"), 100, 100000)
    if budget is None:
        notes.append("Бюджет не указан")
    constraints = {
        "month": month,
        "nights": take("nights", _int_in(cons.get("nights"), 1, 30), defaults["nights"]),
        "adults": take("adults", _int_in(cons.get("adults"), 1, 10), defaults["adults"]),
        "children": take("children", _int_in(cons.get("children"), 0, 10), defaults["children"]),
        "budget_usd": take("budget_usd", budget, None),
        "visa_free_only": take("visa_free_only", visa, False),
        "max_flight_hours": take("max_flight_hours", _float_in(cons.get("max_flight_hours"), 1, 24), None),
        "preferred_climate": take("preferred_climate", climate, None),
        "excluded_country_ids": [],
    }

    city_w, city_rec = _weights(raw.get("weights"), [c.code for c in city_criteria()], defaults["city_weight"])
    recognized |= {f"weights.{c}" for c in city_rec}
    hotel = raw.get("hotel") if isinstance(raw.get("hotel"), dict) else {}
    hotel_w, hotel_rec = _weights(hotel.get("weights"), [c.code for c in hotel_criteria()], defaults["hotel_weight"])
    recognized |= {f"hotel.weights.{c}" for c in hotel_rec}
    min_stars = _int_in(hotel.get("min_stars"), 1, 5)
    if min_stars is not None:
        recognized.add("hotel.min_stars")
    amenities = [a for a in (hotel.get("amenities") or []) if a in amenity_codes()]
    if amenities:
        recognized.add("hotel.amenities")
    categories = [c for c in (raw.get("interest_categories") or []) if c in category_codes()]
    if categories:
        recognized.add("interest_categories")
    interests = raw.get("interests_text") if isinstance(raw.get("interests_text"), str) else ""
    if interests.strip():
        recognized.add("interests_text")

    draft = ProfileInput.model_validate(
        {
            "name": DRAFT_NAME,
            "source": "text",
            "constraints": constraints,
            "weights": city_w,
            "interests_text": interests.strip()[:1000],
            "interest_categories": categories,
            "hotel": {"weights": hotel_w, "min_stars": min_stars, "amenities": amenities},
        }
    )
    return draft, recognized, notes


async def parse_profile_text(
    session: AsyncSession, ai: AIClient, text: str, user_id: int, today: date | None = None
) -> ParseResult:
    today = today or date.today()
    criteria = (
        await session.scalars(select(Criterion).where(Criterion.is_active.is_(True)).order_by(Criterion.sort_order))
    ).all()
    categories = (await session.scalars(select(AttractionCategory).order_by(AttractionCategory.id))).all()
    amenities = (await session.scalars(select(Amenity).order_by(Amenity.id))).all()
    try:
        resp = await ai.parse_profile(
            text,
            today.isoformat(),
            criteria=[{"code": c.code, "name": c.name, "level": c.level} for c in criteria],
            categories=[{"code": c.code, "name": c.name} for c in categories],
            amenities=[{"code": a.code, "name": a.name} for a in amenities],
            user_id=user_id,
        )
        raw = resp["draft"] if isinstance(resp.get("draft"), dict) else {}
    except (AIServiceError, KeyError, TypeError) as exc:
        raise ai_unavailable(
            "Интеллектуальный сервис недоступен: разбор текста невозможен, заполните анкету вручную"
        ) from exc

    draft, recognized, extra_notes = complete_draft(raw, today)
    ai_recognized = [r for r in resp.get("recognized") or [] if isinstance(r, str)]
    ordered = [r for r in ai_recognized if r in recognized] + sorted(recognized - set(ai_recognized))
    notes = [n for n in resp.get("notes") or [] if isinstance(n, str)] + extra_notes
    mode = "fallback" if (resp.get("meta") or {}).get("mode") == "fallback" else "llm"
    return ParseResult(
        draft=draft,
        recognized=ordered,
        notes=notes,
        mode=mode,
        warning=WARNING_FALLBACK if mode == "fallback" else None,
    )
