"""GET /api/recommendations/{run_id}/sensitivity, POST /api/recommendations/{run_id}/what-if."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.features.sensitivity.service import WhatIfInput, sensitivity, what_if
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/recommendations", tags=["Подбор: чувствительность"], responses=errors(401, 403))


@router.get("/{run_id}/sensitivity", responses=errors(400, 404, 503), summary="Устойчивость лидера к изменению весов")
async def get_sensitivity(
    run_id: int,
    method: str = Query("topsis", description="Метод: topsis, saw или vikor"),
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    return await sensitivity(session, ai, user, run_id, method)


@router.post(
    "/{run_id}/what-if", responses=errors(400, 404, 422, 503), summary="Пересчёт рейтинга с другими весами (без записи)"
)
async def post_what_if(
    run_id: int,
    body: WhatIfInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    return await what_if(session, ai, user, run_id, body)
