"""Подборки (раздел 8 контракта 03)."""

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.db import get_session
from app.features import hooks
from app.models import User
from app.schemas.common import Page
from app.schemas.selections import SelectionInput, SelectionOut, SelectionShort
from app.security.deps import require_tourist
from app.services import selections as service

router = APIRouter(prefix="/selections", tags=["Подборки"], responses=errors(401, 403))


@router.post("", response_model=SelectionOut, status_code=201, responses=errors(404, 422), summary="Сохранить подборку")
async def create(
    body: SelectionInput,
    request: Request,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
):
    # Диплом: тело может содержать дополнительные поля (route), которых нет в SelectionInput.
    extra = await request.json() if hooks.selection_hooks_active() else None
    selection = await service.create_selection(session, ai, user, body, extra if isinstance(extra, dict) else None)
    selection = await service.get_user_selection(session, user, selection.id)
    return await _out(session, selection, status_code=201)


async def _out(session: AsyncSession, selection, status_code: int = 200):
    out = await service.selection_out(session, selection)
    if not hooks.selection_hooks_active():
        return out
    extras = await hooks.selection_extras(session, selection)  # диплом: route, rating
    return JSONResponse({**out.model_dump(mode="json"), **extras}, status_code=status_code)


@router.get("", response_model=Page[SelectionShort], summary="Мои подборки")
async def list_selections(
    pg: Pagination = Depends(pagination),
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> Page[SelectionShort]:
    items, total = await service.list_selections(session, user, pg.page, pg.page_size)
    return Page(items=items, total=total, page=pg.page, page_size=pg.page_size)


@router.get("/{selection_id}", response_model=SelectionOut, responses=errors(404), summary="Подборка")
async def get(selection_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)):
    return await _out(session, await service.get_user_selection(session, user, selection_id))


@router.delete("/{selection_id}", status_code=204, responses=errors(404), summary="Удалить подборку")
async def delete(
    selection_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> Response:
    selection = await service.get_user_selection(session, user, selection_id)
    await session.delete(selection)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
