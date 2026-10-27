from __future__ import annotations

from fastapi import APIRouter, Request

from app.errors import EmbeddingsUnavailableError
from app.resilience.cache import sha256_text
from app.schemas import EmbedFailed, EmbedRequest, EmbedResponse, EmbedVector
from app.services.embedding import EmbeddingsUnavailable
from app.services.meta import Meta, Stopwatch

router = APIRouter(tags=["embeddings"])


@router.post("/embed", response_model=EmbedResponse, summary="Векторы текстов (до 64 за запрос)")
async def embed(body: EmbedRequest, request: Request) -> EmbedResponse:
    watch = Stopwatch()
    service = request.app.state.embedding_service
    ok = [it for it in body.items if it.text.strip()]
    failed = [EmbedFailed(id=it.id, reason="Пустой текст") for it in body.items if not it.text.strip()]
    try:
        matrix, cached = await service.embed([it.text for it in ok])
    except EmbeddingsUnavailable as exc:
        raise EmbeddingsUnavailableError(str(exc)) from exc
    vectors = [
        EmbedVector(id=it.id, vector=[round(float(x), 6) for x in row], source_hash=sha256_text(it.text))
        for it, row in zip(ok, matrix, strict=True)
    ]
    provider = service.provider
    return EmbedResponse(
        model=provider.model,
        dim=service.dim or request.app.state.settings.embed_dim,
        vectors=vectors,
        failed=failed,
        meta=Meta(
            operation="embed",
            provider=provider.name,
            model=provider.model,
            mode="embeddings",
            cached=cached,
            latency_ms=watch.ms,
        ),
    )
