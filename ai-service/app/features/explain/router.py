"""POST /v1/explain — обоснование подборки от языковой модели (флаг `ai_explanation`)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.features.explain.schemas import ExplainRequest, ExplainResponse

router = APIRouter(tags=["explain"])


@router.post("/explain", response_model=ExplainResponse, summary="Обоснование подборки (LLM с проверкой фактов)")
async def explain(body: ExplainRequest, request: Request) -> dict:
    outcome = await request.app.state.explain_service.explain(body)
    return outcome.to_dict()
