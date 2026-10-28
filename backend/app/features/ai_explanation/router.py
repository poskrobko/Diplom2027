"""POST /api/recommendations/{run_id}/explanation — обоснование подбора от языковой модели."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import errors
from app.db import get_session
from app.features.ai_explanation.service import explanation
from app.models import User
from app.security.deps import require_tourist

router = APIRouter(prefix="/recommendations", tags=["Подбор: обоснование"], responses=errors(401, 403))


class ExplanationOut(BaseModel):
    text: str
    mode: Literal["llm", "template"]
    generated_at: datetime


@router.post(
    "/{run_id}/explanation", response_model=ExplanationOut, responses=errors(404), summary="Обоснование подбора от LLM"
)
async def post_explanation(
    run_id: int,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> ExplanationOut:
    return ExplanationOut(**await explanation(session, ai, user, run_id))
