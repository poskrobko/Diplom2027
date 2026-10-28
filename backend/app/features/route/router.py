"""POST /api/recommendations/{run_id}/cities/{city_id}/route — маршрут по дням."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.features.route.service import RouteRequest, build_route
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/recommendations", tags=["Подбор: маршрут"], responses=errors(401, 403))


@router.post(
    "/{run_id}/cities/{city_id}/route", responses=errors(404, 422, 503), summary="Маршрут по дням в выбранном городе"
)
async def post_route(
    run_id: int,
    city_id: int,
    body: RouteRequest | None = None,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    return await build_route(session, ai, user, run_id, city_id, body or RouteRequest())
