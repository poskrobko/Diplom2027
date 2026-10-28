"""GET /api/kb/completeness — полнота базы знаний (эксперт)."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.common import errors
from app.db import get_session
from app.features.kb_completeness.service import completeness
from app.security.deps import require_expert

router = APIRouter(
    prefix="/kb", tags=["База знаний: полнота"], dependencies=[Depends(require_expert)], responses=errors(401, 403)
)


@router.get("/completeness", summary="Полнота данных по городам")
async def get_completeness(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return await completeness(session)
