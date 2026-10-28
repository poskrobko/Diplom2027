"""PUT /api/selections/{id}/rating, POST /api/profiles/{id}/apply-suggestion."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.features.profile_learning.service import ApplySuggestionInput, RatingInput, apply_suggestion, rate_selection
from app.models import User
from app.schemas.profiles import ProfileOut
from app.security.deps import require_tourist
from app.services.profiles import load_reference_maps, profile_to_out

router = APIRouter(tags=["Обучение профиля"], responses=errors(401, 403))


@router.put(
    "/selections/{selection_id}/rating",
    responses=errors(404, 422),
    summary="Оценить подборку и получить предложение новых весов",
)
async def put_rating(
    selection_id: int,
    body: RatingInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    return await rate_selection(session, ai, user, selection_id, body)


@router.post(
    "/profiles/{profile_id}/apply-suggestion",
    response_model=ProfileOut,
    responses=errors(404, 422),
    summary="Применить предложенные веса к профилю",
)
async def post_apply(
    profile_id: int,
    body: ApplySuggestionInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> ProfileOut:
    profile = await apply_suggestion(session, user, profile_id, body)
    return profile_to_out(profile, await load_reference_maps(session))
