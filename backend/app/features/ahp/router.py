"""Попарные сравнения профиля: GET/PUT /api/profiles/{id}/ahp, PUT /api/profiles/{id}/weight-mode."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.features.ahp.service import AhpInput, WeightModeInput, ahp_view, change_weight_mode, save_ahp
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/profiles", tags=["Профили: попарные сравнения (МАИ)"], responses=errors(401, 403))


@router.get("/{profile_id}/ahp", responses=errors(404), summary="Попарные сравнения и веса МАИ")
async def get_ahp(
    profile_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    return await ahp_view(session, user, profile_id)


@router.put("/{profile_id}/ahp", responses=errors(404, 422, 503), summary="Сохранить сравнения и пересчитать веса")
async def put_ahp(
    profile_id: int,
    body: AhpInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    return await save_ahp(session, ai, user, profile_id, body)


@router.put("/{profile_id}/weight-mode", responses=errors(400, 404, 422), summary="Способ задания весов")
async def put_weight_mode(
    profile_id: int,
    body: WeightModeInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    return await change_weight_mode(session, user, profile_id, body.mode)
