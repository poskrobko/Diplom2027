"""Запросы к справочнику для каталога и базы знаний."""

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.errors import not_found
from app.models import Attraction, City, Country, Hotel


def city_detail_options():
    return (
        selectinload(City.country),
        selectinload(City.climate),
        selectinload(City.scores),
        selectinload(City.hotels).selectinload(Hotel.amenities),
        selectinload(City.attractions),
    )


async def get_city(session: AsyncSession, city_id: int, public: bool) -> City:
    """public=True — для каталога: архивные город/страна считаются отсутствующими."""
    city = await session.scalar(select(City).where(City.id == city_id).options(*city_detail_options()))
    if city is None or (public and (city.is_archived or city.country.is_archived)):
        raise not_found("Город не найден")
    return city


async def get_country(session: AsyncSession, country_id: int, public: bool) -> Country:
    country = await session.scalar(
        select(Country).where(Country.id == country_id).options(selectinload(Country.cities).selectinload(City.country))
    )
    if country is None or (public and country.is_archived):
        raise not_found("Страна не найдена")
    return country


async def get_hotel(session: AsyncSession, hotel_id: int, public: bool) -> Hotel:
    hotel = await session.scalar(
        select(Hotel)
        .where(Hotel.id == hotel_id)
        .options(selectinload(Hotel.amenities), selectinload(Hotel.city).selectinload(City.country))
    )
    if hotel is None or (public and _hidden(hotel.is_archived, hotel.city)):
        raise not_found("Отель не найден")
    return hotel


async def get_attraction(session: AsyncSession, attraction_id: int, public: bool) -> Attraction:
    attraction = await session.scalar(
        select(Attraction)
        .where(Attraction.id == attraction_id)
        .options(selectinload(Attraction.city).selectinload(City.country))
    )
    if attraction is None or (public and _hidden(attraction.is_archived, attraction.city)):
        raise not_found("Достопримечательность не найдена")
    return attraction


def _hidden(is_archived: bool, city: City) -> bool:
    return is_archived or city.is_archived or city.country.is_archived


def cities_query(country_id: int | None, search: str | None, include_archived: bool) -> Select:
    stmt = select(City).join(Country)
    if not include_archived:
        stmt = stmt.where(City.is_archived.is_(False), Country.is_archived.is_(False))
    if country_id is not None:
        stmt = stmt.where(City.country_id == country_id)
    if search:
        stmt = stmt.where(City.name.ilike(f"%{escape_like(search.strip())}%", escape="\\"))
    return stmt


async def paginate(session: AsyncSession, stmt: Select, order_by, offset: int, limit: int, *options):
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = (await session.scalars(stmt.order_by(*order_by).offset(offset).limit(limit).options(*options))).all()
    return list(rows), total


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def country_city_counts(session: AsyncSession, include_archived: bool) -> dict[int, int]:
    stmt = select(City.country_id, func.count()).group_by(City.country_id)
    if not include_archived:
        stmt = stmt.where(City.is_archived.is_(False))
    return dict((await session.execute(stmt)).all())
