"""Импорт справочника (эксперт): загрузка с предпросмотром, commit, история, шаблоны."""

from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.config import get_settings
from app.db import get_session, get_session_factory
from app.features.kb_import import service
from app.features.kb_import.parsing import MAX_BYTES
from app.models import User
from app.security.deps import require_expert
from app.services.embeddings import refresh_embeddings_background

router = APIRouter(
    prefix="/kb/import",
    tags=["База знаний: импорт"],
    dependencies=[Depends(require_expert)],
    responses=errors(401, 403),
)

Entity = Literal["cities", "hotels", "attractions", "climate"]


def _refresh(tasks: BackgroundTasks, ai: AIClient, ids: list[int]) -> None:
    """Изменённые достопримечательности — пересчёт векторов в фоне (best effort, как в базе знаний)."""
    if ids and get_settings().auto_embed:
        tasks.add_task(refresh_embeddings_background, get_session_factory(), ai, ids)


@router.post("", responses=errors(422), summary="Загрузить файл (CSV или JSON): предпросмотр или импорт")
async def upload(
    tasks: BackgroundTasks,
    entity: Entity = Query(..., description="cities, hotels, attractions или climate"),
    dry_run: bool = Query(True, description="true — только проверка, ничего не записывается в справочник"),
    file: UploadFile = File(..., description="CSV (UTF-8, разделитель «;» или «,») или JSON в формате seed"),
    user: User = Depends(require_expert),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    content = await file.read(MAX_BYTES + 1)
    job, ids = await service.run_import(session, user, entity, file.filename or "", content, dry_run)
    _refresh(tasks, ai, ids)
    return job


@router.post("/{job_id}/commit", responses=errors(400, 404, 409), summary="Импортировать проверенный файл")
async def commit(
    job_id: int,
    tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    job, ids = await service.commit_job(session, job_id)
    _refresh(tasks, ai, ids)
    return job


@router.get("/jobs", summary="История импорта")
async def jobs(pg: Pagination = Depends(pagination), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    items, total = await service.list_jobs(session, pg.page, pg.page_size)
    return {"items": items, "total": total, "page": pg.page, "page_size": pg.page_size}


@router.get("/jobs/{job_id}", responses=errors(404), summary="Задание импорта с ошибками")
async def job(job_id: int, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return await service.job_view(session, await service.get_job(session, job_id))


@router.get("/template", summary="Шаблон файла импорта")
async def template(entity: Entity = Query(...), format: Literal["csv", "json"] = Query("csv")) -> Response:
    body, media_type, name = service.template(entity, format)
    return Response(body, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})
