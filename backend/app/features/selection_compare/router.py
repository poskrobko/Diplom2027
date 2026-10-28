"""GET /api/selections/compare?ids=1,2,3 — сравнение подборок."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.features.selection_compare.service import compare
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/selections", tags=["Подборки: сравнение"], responses=errors(401, 403))


@router.get("/compare", responses=errors(404, 422), summary="Сравнение 2–3 своих подборок")
async def get_compare(
    ids: str = Query(..., description="Номера подборок через запятую, например 1,2,3"),
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    return await compare(session, user, ids)
