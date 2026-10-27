"""Каталог — просмотр справочника для всех (раздел 4 контракта 03). Архивные объекты скрыты."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.common import Pagination, errors, pagination
from app.db import get_session
from app.models import City, Country
from app.schemas.catalog import AttractionOut, CityDetail, CityShort, CountryOut, CountryShort, HotelOut
from app.schemas.common import Page
from app.services import catalog as q
from app.services.presenters import attraction_out, city_detail, city_short, country_out, country_short, hotel_out

router = APIRouter(prefix="/catalog", tags=["Каталог"])


@router.get("/countries", response_model=list[CountryShort], summary="Страны")
async def countries(session: AsyncSession = Depends(get_session)) -> list[CountryShort]:
    counts = await q.country_city_counts(session, include_archived=False)
    rows = (await session.scalars(select(Country).where(Country.is_archived.is_(False)).order_by(Country.name))).all()
    return [country_short(c, counts.get(c.id, 0)) for c in rows]


@router.get("/countries/{country_id}", response_model=CountryOut, responses=errors(404), summary="Страна")
async def country(country_id: int, session: AsyncSession = Depends(get_session)) -> CountryOut:
    return country_out(await q.get_country(session, country_id, public=True))


@router.get("/cities", response_model=Page[CityShort], summary="Города")
async def cities(
    country_id: int | None = Query(None),
    search: str | None = Query(None, max_length=100),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[CityShort]:
    rows, total = await q.paginate(
        session,
        q.cities_query(country_id, search, include_archived=False),
        (City.name, City.id),
        pg.offset,
        pg.page_size,
        selectinload(City.country),
    )
    return Page(items=[city_short(c) for c in rows], total=total, page=pg.page, page_size=pg.page_size)


@router.get("/cities/{city_id}", response_model=CityDetail, responses=errors(404), summary="Карточка города")
async def city(city_id: int, session: AsyncSession = Depends(get_session)) -> CityDetail:
    return city_detail(await q.get_city(session, city_id, public=True))


@router.get("/hotels/{hotel_id}", response_model=HotelOut, responses=errors(404), summary="Отель")
async def hotel(hotel_id: int, session: AsyncSession = Depends(get_session)) -> HotelOut:
    return hotel_out(await q.get_hotel(session, hotel_id, public=True))


@router.get(
    "/attractions/{attraction_id}", response_model=AttractionOut, responses=errors(404), summary="Достопримечательность"
)
async def attraction(attraction_id: int, session: AsyncSession = Depends(get_session)) -> AttractionOut:
    return attraction_out(await q.get_attraction(session, attraction_id, public=True))
