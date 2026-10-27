"""База знаний — ведение справочника экспертом (раздел 5 контракта 03). Доступ: expert, admin.

Физического удаления нет: объекты архивируются (is_archived) и восстанавливаются.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError, get_ai_client
from app.api.common import Pagination, errors, pagination
from app.config import get_settings
from app.db import get_session, get_session_factory
from app.errors import AppError, ai_unavailable, validation_failed
from app.models import (
    Amenity,
    Attraction,
    AttractionCategory,
    City,
    CityClimate,
    CityScore,
    Country,
    Criterion,
    Hotel,
    User,
)
from app.schemas.catalog import AttractionKB, CityDetailKB, CityShortKB, CountryKB, HotelKB
from app.schemas.common import Page
from app.schemas.kb import (
    AttractionInput,
    CityInput,
    ClimateInput,
    CountryInput,
    EmbeddingsRebuildRequest,
    EmbeddingsRebuildResult,
    EmbeddingsStatus,
    HotelInput,
    ScoreInput,
)
from app.security.deps import require_expert
from app.services import catalog as q
from app.services.embeddings import embeddings_status, rebuild_embeddings, refresh_embeddings_background
from app.services.presenters import attraction_kb, city_detail_kb, city_short_kb, country_kb, hotel_kb

router = APIRouter(
    prefix="/kb", tags=["База знаний"], dependencies=[Depends(require_expert)], responses=errors(401, 403)
)


def _no_content() -> Response:
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- страны ---


async def _check_country_unique(session: AsyncSession, body: CountryInput, exclude_id: int | None = None) -> None:
    stmt = select(Country).where((Country.name == body.name) | (Country.iso_code == body.iso_code))
    if exclude_id is not None:
        stmt = stmt.where(Country.id != exclude_id)
    clash = await session.scalar(stmt)
    if clash is not None:
        field = "name" if clash.name == body.name else "iso_code"
        raise AppError(
            409, "country_exists", "Страна с таким названием или кодом уже есть", {field: "Значение уже используется"}
        )


@router.get("/countries", response_model=list[CountryKB], summary="Страны (с архивными по запросу)")
async def list_countries(
    include_archived: bool = Query(False), session: AsyncSession = Depends(get_session)
) -> list[CountryKB]:
    stmt = select(Country).options(selectinload(Country.cities).selectinload(City.country)).order_by(Country.name)
    if not include_archived:
        stmt = stmt.where(Country.is_archived.is_(False))
    return [country_kb(c) for c in (await session.scalars(stmt)).all()]


@router.get("/countries/{country_id}", response_model=CountryKB, responses=errors(404), summary="Страна")
async def get_country(country_id: int, session: AsyncSession = Depends(get_session)) -> CountryKB:
    return country_kb(await q.get_country(session, country_id, public=False))


@router.post(
    "/countries", response_model=CountryKB, status_code=201, responses=errors(409, 422), summary="Добавить страну"
)
async def create_country(body: CountryInput, session: AsyncSession = Depends(get_session)) -> CountryKB:
    await _check_country_unique(session, body)
    country = Country(**body.model_dump())
    session.add(country)
    await session.commit()
    return country_kb(await q.get_country(session, country.id, public=False))


@router.put(
    "/countries/{country_id}", response_model=CountryKB, responses=errors(404, 409, 422), summary="Изменить страну"
)
async def update_country(
    country_id: int, body: CountryInput, session: AsyncSession = Depends(get_session)
) -> CountryKB:
    country = await q.get_country(session, country_id, public=False)
    await _check_country_unique(session, body, exclude_id=country_id)
    for key, value in body.model_dump().items():
        setattr(country, key, value)
    await session.commit()
    session.expire(country)
    return country_kb(await q.get_country(session, country_id, public=False))


@router.post("/countries/{country_id}/archive", status_code=204, responses=errors(404), summary="В архив")
async def archive_country(country_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_country(session, country_id, public=False)).is_archived = True
    await session.commit()
    return _no_content()


@router.post("/countries/{country_id}/restore", status_code=204, responses=errors(404), summary="Из архива")
async def restore_country(country_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_country(session, country_id, public=False)).is_archived = False
    await session.commit()
    return _no_content()


# --- города ---


async def _check_city(session: AsyncSession, body: CityInput, exclude_id: int | None = None) -> None:
    if await session.get(Country, body.country_id) is None:
        raise validation_failed({"country_id": "Страна не найдена"})
    stmt = select(City.id).where(City.country_id == body.country_id, City.name == body.name)
    if exclude_id is not None:
        stmt = stmt.where(City.id != exclude_id)
    if await session.scalar(stmt) is not None:
        raise AppError(
            409, "city_exists", "Город с таким названием в этой стране уже есть", {"name": "Значение уже используется"}
        )


@router.get("/cities", response_model=Page[CityShortKB], summary="Города")
async def list_cities(
    country_id: int | None = Query(None),
    include_archived: bool = Query(False),
    search: str | None = Query(None, max_length=100),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[CityShortKB]:
    rows, total = await q.paginate(
        session,
        q.cities_query(country_id, search, include_archived),
        (City.name, City.id),
        pg.offset,
        pg.page_size,
        selectinload(City.country),
    )
    return Page(items=[city_short_kb(c) for c in rows], total=total, page=pg.page, page_size=pg.page_size)


@router.get("/cities/{city_id}", response_model=CityDetailKB, responses=errors(404), summary="Карточка города")
async def get_city(city_id: int, session: AsyncSession = Depends(get_session)) -> CityDetailKB:
    return city_detail_kb(await q.get_city(session, city_id, public=False))


@router.post(
    "/cities", response_model=CityDetailKB, status_code=201, responses=errors(409, 422), summary="Добавить город"
)
async def create_city(body: CityInput, session: AsyncSession = Depends(get_session)) -> CityDetailKB:
    await _check_city(session, body)
    city = City(**body.model_dump())
    session.add(city)
    await session.commit()
    return city_detail_kb(await q.get_city(session, city.id, public=False))


@router.put("/cities/{city_id}", response_model=CityDetailKB, responses=errors(404, 409, 422), summary="Изменить город")
async def update_city(city_id: int, body: CityInput, session: AsyncSession = Depends(get_session)) -> CityDetailKB:
    city = await q.get_city(session, city_id, public=False)
    await _check_city(session, body, exclude_id=city_id)
    for key, value in body.model_dump().items():
        setattr(city, key, value)
    await session.commit()
    session.expire(city)
    return city_detail_kb(await q.get_city(session, city_id, public=False))


@router.post("/cities/{city_id}/archive", status_code=204, responses=errors(404), summary="В архив")
async def archive_city(city_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_city(session, city_id, public=False)).is_archived = True
    await session.commit()
    return _no_content()


@router.post("/cities/{city_id}/restore", status_code=204, responses=errors(404), summary="Из архива")
async def restore_city(city_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_city(session, city_id, public=False)).is_archived = False
    await session.commit()
    return _no_content()


@router.put(
    "/cities/{city_id}/climate",
    status_code=204,
    responses=errors(404, 422),
    summary="Климат по месяцам (ровно 12 записей)",
)
async def put_climate(city_id: int, body: list[ClimateInput], session: AsyncSession = Depends(get_session)) -> Response:
    city = await q.get_city(session, city_id, public=False)
    months = sorted(item.month for item in body)
    if months != list(range(1, 13)):
        raise validation_failed({"body": "Нужно указать данные ровно за 12 месяцев, по одной записи на месяц"})
    city.climate = []
    await session.flush()
    city.climate = [CityClimate(**item.model_dump()) for item in sorted(body, key=lambda i: i.month)]
    await session.commit()
    return _no_content()


@router.put("/cities/{city_id}/scores", status_code=204, responses=errors(404, 422), summary="Экспертные оценки города")
async def put_scores(
    city_id: int,
    body: list[ScoreInput],
    session: AsyncSession = Depends(get_session),
    user: User = Depends(require_expert),
) -> Response:
    city = await q.get_city(session, city_id, public=False)
    expert = {
        c.code: c for c in (await session.scalars(select(Criterion).where(Criterion.value_source == "expert"))).all()
    }
    bad = {
        f"{i}.criterion_code": "Критерий не оценивается экспертом"
        for i, item in enumerate(body)
        if item.criterion_code not in expert
    }
    if bad:
        raise validation_failed(bad)
    current = {s.criterion_id: s for s in city.scores}
    for item in body:
        criterion = expert[item.criterion_code]
        score = current.get(criterion.id)
        if score is None:
            city.scores.append(CityScore(criterion_id=criterion.id, value=item.value, updated_by=user.id))
        else:
            score.value = item.value  # type: ignore[assignment]
            score.updated_by = user.id
    await session.commit()
    return _no_content()


# --- отели ---


async def _amenities(session: AsyncSession, codes: list[str]) -> list[Amenity]:
    found = {a.code: a for a in (await session.scalars(select(Amenity).where(Amenity.code.in_(codes)))).all()}
    unknown = [c for c in codes if c not in found]
    if unknown:
        raise validation_failed({"amenity_codes": f"Неизвестные удобства: {', '.join(unknown)}"})
    return [found[c] for c in dict.fromkeys(codes)]


async def _check_unique_in_city(
    session: AsyncSession, model, city_id: int, name: str, exclude_id: int | None, code: str
) -> None:
    if await session.get(City, city_id) is None:
        raise validation_failed({"city_id": "Город не найден"})
    stmt = select(model.id).where(model.city_id == city_id, model.name == name)
    if exclude_id is not None:
        stmt = stmt.where(model.id != exclude_id)
    if await session.scalar(stmt) is not None:
        raise AppError(
            409, code, "Объект с таким названием в этом городе уже есть", {"name": "Значение уже используется"}
        )


@router.get("/hotels", response_model=Page[HotelKB], summary="Отели")
async def list_hotels(
    city_id: int | None = Query(None),
    include_archived: bool = Query(False),
    search: str | None = Query(None, max_length=100),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[HotelKB]:
    stmt = select(Hotel)
    if city_id is not None:
        stmt = stmt.where(Hotel.city_id == city_id)
    if not include_archived:
        stmt = stmt.where(Hotel.is_archived.is_(False))
    if search:
        stmt = stmt.where(Hotel.name.ilike(f"%{q.escape_like(search.strip())}%", escape="\\"))
    rows, total = await q.paginate(
        session, stmt, (Hotel.name, Hotel.id), pg.offset, pg.page_size, selectinload(Hotel.amenities)
    )
    return Page(items=[hotel_kb(h) for h in rows], total=total, page=pg.page, page_size=pg.page_size)


@router.get("/hotels/{hotel_id}", response_model=HotelKB, responses=errors(404), summary="Отель")
async def get_hotel(hotel_id: int, session: AsyncSession = Depends(get_session)) -> HotelKB:
    return hotel_kb(await q.get_hotel(session, hotel_id, public=False))


@router.post("/hotels", response_model=HotelKB, status_code=201, responses=errors(409, 422), summary="Добавить отель")
async def create_hotel(body: HotelInput, session: AsyncSession = Depends(get_session)) -> HotelKB:
    await _check_unique_in_city(session, Hotel, body.city_id, body.name, None, "hotel_exists")
    amenities = await _amenities(session, body.amenity_codes)
    hotel = Hotel(**body.model_dump(exclude={"amenity_codes"}))
    hotel.amenities = amenities
    session.add(hotel)
    await session.commit()
    return hotel_kb(await q.get_hotel(session, hotel.id, public=False))


@router.put("/hotels/{hotel_id}", response_model=HotelKB, responses=errors(404, 409, 422), summary="Изменить отель")
async def update_hotel(hotel_id: int, body: HotelInput, session: AsyncSession = Depends(get_session)) -> HotelKB:
    hotel = await q.get_hotel(session, hotel_id, public=False)
    await _check_unique_in_city(session, Hotel, body.city_id, body.name, hotel_id, "hotel_exists")
    amenities = await _amenities(session, body.amenity_codes)
    for key, value in body.model_dump(exclude={"amenity_codes"}).items():
        setattr(hotel, key, value)
    hotel.amenities = amenities
    await session.commit()
    session.expire(hotel)
    return hotel_kb(await q.get_hotel(session, hotel_id, public=False))


@router.post("/hotels/{hotel_id}/archive", status_code=204, responses=errors(404), summary="В архив")
async def archive_hotel(hotel_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_hotel(session, hotel_id, public=False)).is_archived = True
    await session.commit()
    return _no_content()


@router.post("/hotels/{hotel_id}/restore", status_code=204, responses=errors(404), summary="Из архива")
async def restore_hotel(hotel_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_hotel(session, hotel_id, public=False)).is_archived = False
    await session.commit()
    return _no_content()


# --- достопримечательности ---


async def _category(session: AsyncSession, code: str) -> AttractionCategory:
    category = await session.scalar(select(AttractionCategory).where(AttractionCategory.code == code))
    if category is None:
        raise validation_failed({"category_code": "Неизвестная категория"})
    return category


def _schedule_embedding(tasks: BackgroundTasks, ai: AIClient, attraction_id: int) -> None:
    """Вектор устарел (source_hash не совпадает) — пересчитываем в фоне после ответа (best effort)."""
    if get_settings().auto_embed:
        tasks.add_task(refresh_embeddings_background, get_session_factory(), ai, [attraction_id])


@router.get("/attractions", response_model=Page[AttractionKB], summary="Достопримечательности")
async def list_attractions(
    city_id: int | None = Query(None),
    include_archived: bool = Query(False),
    search: str | None = Query(None, max_length=100),
    pg: Pagination = Depends(pagination),
    session: AsyncSession = Depends(get_session),
) -> Page[AttractionKB]:
    stmt = select(Attraction)
    if city_id is not None:
        stmt = stmt.where(Attraction.city_id == city_id)
    if not include_archived:
        stmt = stmt.where(Attraction.is_archived.is_(False))
    if search:
        stmt = stmt.where(Attraction.name.ilike(f"%{q.escape_like(search.strip())}%", escape="\\"))
    rows, total = await q.paginate(session, stmt, (Attraction.name, Attraction.id), pg.offset, pg.page_size)
    return Page(items=[attraction_kb(a) for a in rows], total=total, page=pg.page, page_size=pg.page_size)


@router.get(
    "/attractions/{attraction_id}", response_model=AttractionKB, responses=errors(404), summary="Достопримечательность"
)
async def get_attraction(attraction_id: int, session: AsyncSession = Depends(get_session)) -> AttractionKB:
    return attraction_kb(await q.get_attraction(session, attraction_id, public=False))


@router.post(
    "/attractions",
    response_model=AttractionKB,
    status_code=201,
    responses=errors(409, 422),
    summary="Добавить достопримечательность",
)
async def create_attraction(
    body: AttractionInput,
    tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> AttractionKB:
    await _check_unique_in_city(session, Attraction, body.city_id, body.name, None, "attraction_exists")
    category = await _category(session, body.category_code)
    attraction = Attraction(**body.model_dump(exclude={"category_code"}), category_id=category.id)
    session.add(attraction)
    await session.commit()
    _schedule_embedding(tasks, ai, attraction.id)
    return attraction_kb(await q.get_attraction(session, attraction.id, public=False))


@router.put(
    "/attractions/{attraction_id}",
    response_model=AttractionKB,
    responses=errors(404, 409, 422),
    summary="Изменить достопримечательность",
)
async def update_attraction(
    attraction_id: int,
    body: AttractionInput,
    tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
) -> AttractionKB:
    attraction = await q.get_attraction(session, attraction_id, public=False)
    await _check_unique_in_city(session, Attraction, body.city_id, body.name, attraction_id, "attraction_exists")
    category = await _category(session, body.category_code)
    for key, value in body.model_dump(exclude={"category_code"}).items():
        setattr(attraction, key, value)
    attraction.category_id = category.id
    await session.commit()
    session.expire(attraction)
    _schedule_embedding(tasks, ai, attraction_id)
    return attraction_kb(await q.get_attraction(session, attraction_id, public=False))


@router.post("/attractions/{attraction_id}/archive", status_code=204, responses=errors(404), summary="В архив")
async def archive_attraction(attraction_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_attraction(session, attraction_id, public=False)).is_archived = True
    await session.commit()
    return _no_content()


@router.post("/attractions/{attraction_id}/restore", status_code=204, responses=errors(404), summary="Из архива")
async def restore_attraction(attraction_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    (await q.get_attraction(session, attraction_id, public=False)).is_archived = False
    await session.commit()
    return _no_content()


# --- векторы достопримечательностей ---


@router.post(
    "/embeddings/rebuild",
    response_model=EmbeddingsRebuildResult,
    responses=errors(503),
    summary="Пересчитать векторы через ИИ-сервис",
)
async def embeddings_rebuild(
    body: EmbeddingsRebuildRequest | None = None,
    session: AsyncSession = Depends(get_session),
    ai: AIClient = Depends(get_ai_client),
    user: User = Depends(require_expert),
) -> EmbeddingsRebuildResult:
    only_stale = True if body is None else body.only_stale
    try:
        report = await rebuild_embeddings(session, ai, only_stale=only_stale, user_id=user.id)
    except AIServiceError as exc:
        raise ai_unavailable("ИИ-сервис или модель эмбеддингов недоступны, повторите попытку позже") from exc
    return EmbeddingsRebuildResult(processed=report.processed, skipped=report.skipped, failed=report.failed)


@router.get("/embeddings/status", response_model=EmbeddingsStatus, summary="Актуальность векторов")
async def embeddings_status_view(session: AsyncSession = Depends(get_session)) -> EmbeddingsStatus:
    status_data = await embeddings_status(session)
    return EmbeddingsStatus(**status_data.__dict__)
