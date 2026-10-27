"""Векторы достопримечательностей: статус актуальности и пересчёт через ИИ-сервис."""

import hashlib
import logging
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError
from app.config import get_settings
from app.models import Attraction, AttractionEmbedding

log = logging.getLogger(__name__)

BATCH_SIZE = 64  # ограничение /v1/embed


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_up_to_date(attraction: Attraction, embedding: AttractionEmbedding | None, model: str) -> bool:
    return (
        embedding is not None
        and embedding.model == model
        and embedding.source_hash == text_hash(attraction.embedding_text)
    )


@dataclass
class EmbeddingsStatusData:
    total: int
    up_to_date: int
    stale: int
    missing: int
    model: str


@dataclass
class RebuildReport:
    processed: int = 0
    skipped: int = 0
    failed: int = 0


async def _active_attractions(session: AsyncSession, ids: list[int] | None = None) -> list[Attraction]:
    stmt = (
        select(Attraction)
        .where(Attraction.is_archived.is_(False))
        .options(selectinload(Attraction.embedding))
        .order_by(Attraction.id)
    )
    if ids is not None:
        stmt = stmt.where(Attraction.id.in_(ids))
    return list((await session.scalars(stmt)).all())


async def embeddings_status(session: AsyncSession) -> EmbeddingsStatusData:
    model = get_settings().embed_model
    up_to_date = stale = missing = 0
    attractions = await _active_attractions(session)
    for a in attractions:
        if a.embedding is None:
            missing += 1
        elif is_up_to_date(a, a.embedding, model):
            up_to_date += 1
        else:
            stale += 1
    return EmbeddingsStatusData(len(attractions), up_to_date, stale, missing, model)


async def rebuild_embeddings(
    session: AsyncSession,
    ai: AIClient,
    only_stale: bool = True,
    ids: list[int] | None = None,
    user_id: int | None = None,
) -> RebuildReport:
    """Пересчитывает векторы пакетами по 64. Если ИИ-сервис недоступен с первого пакета — AIServiceError."""
    model = get_settings().embed_model
    report = RebuildReport()
    todo: list[Attraction] = []
    for a in await _active_attractions(session, ids):
        if only_stale and is_up_to_date(a, a.embedding, model):
            report.skipped += 1
        else:
            todo.append(a)

    for start in range(0, len(todo), BATCH_SIZE):
        batch = todo[start : start + BATCH_SIZE]
        texts = {f"a:{a.id}": a.embedding_text for a in batch}
        try:
            resp = await ai.embed([{"id": key, "text": text} for key, text in texts.items()], user_id=user_id)
        except AIServiceError:
            if report.processed == 0 and start == 0:
                raise
            report.failed += len(batch)
            continue
        got = 0
        for item in resp.get("vectors", []):
            key = str(item.get("id"))
            vector = item.get("vector")
            if key not in texts or not isinstance(vector, list) or not vector:
                continue
            values = {
                "attraction_id": int(key.removeprefix("a:")),
                "model": str(resp.get("model") or model),
                "dim": len(vector),
                "vector": [float(v) for v in vector],
                "source_hash": text_hash(texts[key]),
            }
            stmt = insert(AttractionEmbedding).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[AttractionEmbedding.attraction_id],
                set_={k: stmt.excluded[k] for k in ("model", "dim", "vector", "source_hash")}
                | {"updated_at": func.now()},
            )
            await session.execute(stmt)
            got += 1
        report.processed += got
        report.failed += len(batch) - got
        await session.commit()
    return report


async def refresh_embeddings_background(
    session_factory: async_sessionmaker[AsyncSession], ai: AIClient, attraction_ids: list[int]
) -> None:
    """Фоновый пересчёт после сохранения достопримечательности (best effort, ошибки только в журнал)."""
    try:
        async with session_factory() as session:
            await rebuild_embeddings(session, ai, only_stale=True, ids=attraction_ids)
    except AIServiceError:
        log.info("ИИ-сервис недоступен: вектор будет пересчитан позже")
    except Exception:
        log.exception("Сбой фонового пересчёта векторов")
