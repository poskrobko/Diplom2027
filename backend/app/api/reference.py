"""Справочные данные (раздел 3 контракта 03)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Amenity, AttractionCategory, Criterion
from app.schemas.catalog import CriterionOut
from app.schemas.common import IdCodeName

router = APIRouter(prefix="/reference", tags=["Справочные данные"])


@router.get("/criteria", response_model=list[CriterionOut], summary="Активные критерии")
async def criteria(session: AsyncSession = Depends(get_session)) -> list[Criterion]:
    return list(
        (
            await session.scalars(select(Criterion).where(Criterion.is_active.is_(True)).order_by(Criterion.sort_order))
        ).all()
    )


@router.get("/attraction-categories", response_model=list[IdCodeName], summary="Категории достопримечательностей")
async def categories(session: AsyncSession = Depends(get_session)) -> list[AttractionCategory]:
    return list((await session.scalars(select(AttractionCategory).order_by(AttractionCategory.id))).all())


@router.get("/amenities", response_model=list[IdCodeName], summary="Удобства отелей")
async def amenities(session: AsyncSession = Depends(get_session)) -> list[Amenity]:
    return list((await session.scalars(select(Amenity).order_by(Amenity.id))).all())
