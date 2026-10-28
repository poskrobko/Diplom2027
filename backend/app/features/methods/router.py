"""GET /api/recommendations/{run_id}/methods/{code} — полный ответ выбранного метода."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.features.methods.service import method_details
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/recommendations", tags=["Подбор: методы МПР"], responses=errors(401, 403))


@router.get(
    "/{run_id}/methods/{code}",
    responses=errors(400, 404),
    summary="Результат подбора по выбранному методу (TOPSIS, SAW, VIKOR)",
)
async def get_method(
    run_id: int, code: str, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    return await method_details(session, user, run_id, code)
