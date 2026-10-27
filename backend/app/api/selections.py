"""Подборки (раздел 8 контракта 03)."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.db import get_session
from app.models import User
from app.schemas.common import Page
from app.schemas.selections import SelectionInput, SelectionOut, SelectionShort
from app.security.deps import require_tourist
from app.services import selections as service

router = APIRouter(prefix="/selections", tags=["Подборки"], responses=errors(401, 403))


@router.post("", response_model=SelectionOut, status_code=201, responses=errors(404, 422), summary="Сохранить подборку")
async def create(
    body: SelectionInput,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> SelectionOut:
    selection = await service.create_selection(session, ai, user, body)
    selection = await service.get_user_selection(session, user, selection.id)
    return await service.selection_out(session, selection)


@router.get("", response_model=Page[SelectionShort], summary="Мои подборки")
async def list_selections(
    pg: Pagination = Depends(pagination),
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> Page[SelectionShort]:
    items, total = await service.list_selections(session, user, pg.page, pg.page_size)
    return Page(items=items, total=total, page=pg.page, page_size=pg.page_size)


@router.get("/{selection_id}", response_model=SelectionOut, responses=errors(404), summary="Подборка")
async def get(
    selection_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> SelectionOut:
    return await service.selection_out(session, await service.get_user_selection(session, user, selection_id))


@router.delete("/{selection_id}", status_code=204, responses=errors(404), summary="Удалить подборку")
async def delete(
    selection_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
) -> Response:
    selection = await service.get_user_selection(session, user, selection_id)
    await session.delete(selection)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
