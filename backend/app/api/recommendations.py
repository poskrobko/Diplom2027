"""Подбор (раздел 7 контракта 03): уровень 1 — направления, уровень 2 — внутри города."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.db import get_session
from app.features import hooks
from app.models import User
from app.schemas.common import Page
from app.schemas.recommendations import (
    CityRecommendationResponse,
    RecommendationRequest,
    RecommendationResponse,
    RunShort,
)
from app.security.deps import require_tourist
from app.services.city_recommendation import recommend_in_city
from app.services.recommendation import build_run_response, list_runs, run_recommendation

router = APIRouter(prefix="/recommendations", tags=["Подбор"], responses=errors(401, 403))


@router.post(
    "",
    response_model=RecommendationResponse,
    status_code=201,
    responses={
        200: {"model": RecommendationResponse, "description": "Нет кандидатов после фильтрации"},
        **errors(400, 404, 503),
    },
    summary="Подбор направлений (уровень 1)",
)
async def create_run(
    body: RecommendationRequest,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
):
    response = await run_recommendation(session, ai, user, body.profile_id)
    extras = await hooks.run_response_extras(session, response.run_id)  # диплом: methods, consensus, …
    if not response.results:  # 0 кандидатов — 200 с пустым results (контракт 03 §7)
        return JSONResponse({**response.model_dump(mode="json"), **extras}, status_code=200)
    if extras:
        return JSONResponse({**response.model_dump(mode="json"), **extras}, status_code=201)
    return response


@router.get("", response_model=Page[RunShort], summary="История запусков")
async def history(
    pg: Pagination = Depends(pagination),
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
) -> Page[RunShort]:
    items, total = await list_runs(session, user, pg.page, pg.page_size)
    return Page(items=items, total=total, page=pg.page, page_size=pg.page_size)


@router.get("/{run_id}", response_model=RecommendationResponse, responses=errors(404), summary="Повтор ответа запуска")
async def get_run(
    run_id: int, user: User = Depends(require_tourist), session: AsyncSession = Depends(get_session)
):
    response = await build_run_response(session, run_id, user)
    extras = await hooks.run_response_extras(session, run_id)
    if extras:
        return JSONResponse({**response.model_dump(mode="json"), **extras})
    return response


@router.post(
    "/{run_id}/cities/{city_id}",
    response_model=CityRecommendationResponse,
    responses=errors(404, 503),
    summary="Подбор внутри города (уровень 2)",
)
async def city_level(
    run_id: int,
    city_id: int,
    user: User = Depends(require_tourist),
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> CityRecommendationResponse:
    return (await recommend_in_city(session, ai, user, run_id, city_id)).response
