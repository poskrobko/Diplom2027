from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request

from app.methods.registry import available_methods
from app.schemas import HealthResponse, ModelHealth

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    response_model_exclude_none=True,
    summary="Состояние сервиса и моделей (без токена)",
)
async def health(request: Request) -> HealthResponse:
    st = request.app.state
    llm_ok, emb_ok = await asyncio.gather(st.llm.health(), st.embedder.health())
    return HealthResponse(
        status="ok" if llm_ok and emb_ok else "degraded",
        edition=st.settings.edition,
        methods=[m.code for m in available_methods(st.features)],
        llm=ModelHealth(
            provider=st.llm.name, model=st.llm.model, available=llm_ok, breaker=st.llm_breaker.state.value
        ),
        embeddings=ModelHealth(
            provider=st.embedder.name,
            model=st.embedder.model,
            available=emb_ok,
            breaker=st.embed_breaker.state.value,
            dim=st.embedding_service.dim or st.settings.embed_dim,
        ),
    )
