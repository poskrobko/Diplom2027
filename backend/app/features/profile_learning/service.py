"""Оценка подборки и предложение новых весов профиля (контракт 08 §6).

Сервер сохраняет оценку и собирает вход для /v1/profile/learn: текущие веса 0–5, полезности
u_j ∈ [0, 1] города подборки по критериям (min-max по кандидатам запуска с учётом направления),
оценку и отметки. Предложение не применяется автоматически — только по кнопке пользователя.
"""

from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError
from app.errors import validation_failed
from app.models import Criterion, PreferenceProfile, RecommendationRun, RunResult, User
from app.models.diploma import SelectionRating, SelectionRatingCriterion
from app.schemas.profiles import ProfileInput
from app.services.matrix import EPS
from app.services.profiles import get_user_profile, load_reference_maps, profile_to_input, snapshot_to_input
from app.services.profiles import update_profile as update_profile_service
from app.services.selections import get_user_selection

WARN_AI = "Интеллектуальный сервис недоступен — оценка сохранена, предложение изменения весов не сформировано"


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=5)
    liked: list[str] = Field(default_factory=list, max_length=20)
    disliked: list[str] = Field(default_factory=list, max_length=20)
    comment: str | None = Field(None, max_length=1000)

    @field_validator("liked", "disliked")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))

    @field_validator("comment")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None


class ApplySuggestionInput(BaseModel):
    weights: dict[str, int] = Field(min_length=1)


async def _city_criteria(session: AsyncSession) -> dict[str, Criterion]:
    rows = (
        await session.scalars(select(Criterion).where(Criterion.level == "city", Criterion.is_active.is_(True)))
    ).all()
    return {c.code: c for c in rows}


def utilities(run: RecommendationRun, city_id: int, criteria_by_id: dict[int, Criterion]) -> dict[str, float]:
    """u_j города: (x − min)/(max − min) для max-критериев, (max − x)/(max − min) для min; 1 при равенстве."""
    columns: dict[str, dict[int, float]] = {}
    for result in run.results:
        for rc in result.criteria:
            columns.setdefault(criteria_by_id[rc.criterion_id].code, {})[result.city_id] = float(rc.raw_value)
    out: dict[str, float] = {}
    for code, values in columns.items():
        if city_id not in values:
            continue
        lo, hi, x = min(values.values()), max(values.values()), values[city_id]
        direction = next(c.direction for c in criteria_by_id.values() if c.code == code)
        if hi - lo < EPS:
            out[code] = 1.0
        elif direction == "max":
            out[code] = round((x - lo) / (hi - lo), 4)
        else:
            out[code] = round((hi - x) / (hi - lo), 4)
    return out


async def rate_selection(
    session: AsyncSession, ai: AIClient, user: User, selection_id: int, body: RatingInput
) -> dict[str, Any]:
    selection = await get_user_selection(session, user, selection_id)
    criteria = await _city_criteria(session)
    fields = {}
    for key in ("liked", "disliked"):
        unknown = [c for c in getattr(body, key) if c not in criteria]
        if unknown:
            fields[key] = "Неизвестные критерии: " + ", ".join(unknown)
    both = set(body.liked) & set(body.disliked)
    if both:
        fields["disliked"] = "Критерий не может быть одновременно в «понравилось» и «не понравилось»"
    if fields:
        raise validation_failed(fields)

    await session.execute(delete(SelectionRating).where(SelectionRating.selection_id == selection_id))
    await session.flush()
    session.add(SelectionRating(selection_id=selection_id, rating=body.rating, comment=body.comment))
    await session.flush()
    for key, sentiment in (("liked", "liked"), ("disliked", "disliked")):
        for code in getattr(body, key):
            session.add(
                SelectionRatingCriterion(selection_id=selection_id, criterion_id=criteria[code].id, sentiment=sentiment)
            )
    await session.commit()

    # Профиль, к которому относится предложение: профиль запуска подборки (если он ещё существует).
    run = None
    if selection.run_id is not None:
        run = await session.scalar(
            select(RecommendationRun)
            .where(RecommendationRun.id == selection.run_id)
            .options(selectinload(RecommendationRun.results).selectinload(RunResult.criteria))
        )
    profile_row: PreferenceProfile | None = None
    if run is not None and run.profile_id is not None:
        profile_row = await session.scalar(
            select(PreferenceProfile).where(
                PreferenceProfile.id == run.profile_id, PreferenceProfile.user_id == user.id
            )
        )
    if profile_row is not None:
        profile = profile_to_input(
            await get_user_profile(session, user, profile_row.id), await load_reference_maps(session)
        )
    elif run is not None:
        profile = snapshot_to_input(run.profile_snapshot)
    else:
        profile = None

    response: dict[str, Any] = {
        "rating": await selection_rating_view(session, selection_id),
        "profile_id": None if profile_row is None else profile_row.id,
        "suggestion": None,
        "warning": None,
    }
    if profile is None:
        response["warning"] = "Подбор, из которого сохранена подборка, удалён — предложение весов не сформировано"
        return response
    weights = profile.city_weights()
    criteria_by_id = {c.id: c for c in (await session.scalars(select(Criterion))).all()}
    payload = {
        "weights": weights,
        "utilities": utilities(run, selection.city_id, criteria_by_id) if run is not None else {},
        "rating": body.rating,
        "liked": body.liked,
        "disliked": body.disliked,
    }
    try:
        resp = await ai.profile_learn(payload, user_id=user.id)
        after = {code: int(resp["weights_after"].get(code, w)) for code, w in weights.items()}
        reasons = {str(c["code"]): str(c.get("reason") or "") for c in resp.get("changes", [])}
    except (AIServiceError, KeyError, TypeError, ValueError, AttributeError):
        response["warning"] = WARN_AI
        return response
    after = {code: max(0, min(5, w)) for code, w in after.items()}
    names = {c.code: c.name for c in criteria.values()}
    response["suggestion"] = {
        "weights_before": weights,
        "weights_after": after,
        "changes": [
            {
                "code": code,
                "name": names.get(code, code),
                "from": weights[code],
                "to": after[code],
                "reason": reasons.get(code) or "Корректировка по оценке подборки",
            }
            for code in weights
            if after[code] != weights[code]
        ],
    }
    return response


async def selection_rating_view(session: AsyncSession, selection_id: int) -> dict[str, Any] | None:
    rating = await session.scalar(
        select(SelectionRating)
        .where(SelectionRating.selection_id == selection_id)
        .execution_options(populate_existing=True)
    )
    if rating is None:
        return None
    rows = (
        await session.execute(
            select(Criterion.code, SelectionRatingCriterion.sentiment)
            .join(Criterion, Criterion.id == SelectionRatingCriterion.criterion_id)
            .where(SelectionRatingCriterion.selection_id == selection_id)
            .order_by(Criterion.sort_order)
        )
    ).all()
    return {
        "rating": rating.rating,
        "liked": [code for code, s in rows if s == "liked"],
        "disliked": [code for code, s in rows if s == "disliked"],
        "comment": rating.comment,
        "created_at": rating.created_at.isoformat(),
    }


async def apply_suggestion(session: AsyncSession, user: User, profile_id: int, body: ApplySuggestionInput):
    profile = await get_user_profile(session, user, profile_id)
    data = profile_to_input(profile, await load_reference_maps(session))
    criteria = await _city_criteria(session)
    fields = {f"weights.{k}": "Неизвестный критерий" for k in body.weights if k not in criteria}
    fields.update(
        {f"weights.{k}": "Важность — целое число от 0 до 5" for k, v in body.weights.items() if not 0 <= v <= 5}
    )
    if fields:
        raise validation_failed(fields)
    merged = {**data.city_weights(), **body.weights}
    if not any(v > 0 for v in merged.values()):
        raise validation_failed({"weights": "Укажите важность хотя бы одного критерия (больше 0)"})
    new_data = ProfileInput.model_validate({**data.model_dump(), "weights": merged})
    return await update_profile_service(session, user, profile_id, new_data, reason="learning")
