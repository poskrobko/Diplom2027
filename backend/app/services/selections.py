"""Подборки: сохранение результата подбора (город + отель + достопримечательности + период)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient
from app.errors import not_found, validation_failed
from app.features import hooks
from app.features.registry import method_name
from app.models import Attraction, City, Hotel, RecommendationRun, Selection, SelectionAttraction, User
from app.schemas.profiles import ProfileInput
from app.schemas.recommendations import EstimatedCost
from app.schemas.selections import SelectionAttractionOut, SelectionInput, SelectionOut, SelectionShort
from app.services.city_recommendation import city_trip_cost, recommend_in_city
from app.services.explanation import selection_explanation
from app.services.formatting import MONTHS_NOMINATIVE, plural
from app.services.presenters import attraction_out, city_ref, city_short, hotel_out
from app.services.profiles import snapshot_to_input
from app.services.recommendation import build_run_response


def default_title(city: str, month: int, nights: int) -> str:
    """«<Город>, <месяц> — <N> ночей» (с согласованием: 1 ночь, 3 ночи, 7 ночей)."""
    return f"{city}, {MONTHS_NOMINATIVE[month - 1]} — {nights} {plural(nights, 'ночь', 'ночи', 'ночей')}"


async def _load_city(session: AsyncSession, city_id: int) -> City:
    city = await session.scalar(
        select(City)
        .where(City.id == city_id)
        .options(selectinload(City.country), selectinload(City.hotels).selectinload(Hotel.amenities))
    )
    if city is None:
        raise not_found("Город не найден")
    return city


async def create_selection(
    session: AsyncSession, ai: AIClient, user: User, data: SelectionInput, extra: dict | None = None
) -> Selection:
    """extra — исходное тело запроса (диплом: поле route с маршрутом по дням)."""
    details = await recommend_in_city(session, ai, user, data.run_id, data.city_id, strict=False)
    run = await session.get(RecommendationRun, data.run_id)
    assert run is not None
    profile = snapshot_to_input(run.profile_snapshot)
    city = await _load_city(session, data.city_id)

    hotel: Hotel | None = None
    if data.hotel_id is not None:
        hotel = next((h for h in city.hotels if h.id == data.hotel_id and not h.is_archived), None)
        if hotel is None:
            raise validation_failed({"hotel_id": "Отель не найден в выбранном городе"})
    attractions: list[Attraction] = []
    if data.attraction_ids:
        found = {
            a.id: a
            for a in (
                await session.scalars(
                    select(Attraction).where(
                        Attraction.id.in_(data.attraction_ids),
                        Attraction.city_id == city.id,
                        Attraction.is_archived.is_(False),
                    )
                )
            ).all()
        }
        missing = [i for i in data.attraction_ids if i not in found]
        if missing:
            raise validation_failed(
                {
                    "attraction_ids": "Достопримечательности не найдены в выбранном городе: "
                    + ", ".join(map(str, missing))
                }
            )
        attractions = [found[i] for i in data.attraction_ids]

    hotel_rank = hotel_score = None
    if hotel is not None:
        row = next((h for h in details.response.hotels if h.hotel.id == hotel.id), None)
        if row is not None:
            hotel_rank, hotel_score = row.rank, row.score

    run_view = await build_run_response(session, run.id)
    city_result = next(r for r in run_view.results if r.city.id == city.id)
    cost = _cost(city, profile, hotel)
    explanation = selection_explanation(
        city=city.name,
        country=city.country.name,
        city_rank=details.city_rank,
        candidates=details.candidates,
        city_score=details.city_score,
        method_name=method_name(run.method),
        strengths=city_result.strengths,
        hotel=hotel.name if hotel else None,
        hotel_stars=hotel.stars if hotel else None,
        hotel_rating=float(hotel.rating) if hotel else None,
        hotel_rank=hotel_rank,
        hotels_total=len(details.response.hotels),
        attractions=[a.name for a in attractions],
        total_cost=cost.total,
        cost_parts=cost.model_dump(),
    )
    c = profile.constraints
    selection = Selection(
        user_id=user.id,
        run_id=run.id,
        city_id=city.id,
        hotel_id=hotel.id if hotel else None,
        title=data.title or default_title(city.name, c.month, c.nights),
        month=c.month,
        nights=c.nights,
        travelers=c.adults + c.children,
        city_score=details.city_score,
        hotel_score=hotel_score,
        explanation=explanation,
    )
    selection.attractions = [
        SelectionAttraction(attraction_id=a.id, position=i + 1, match_score=details.attraction_scores.get(a.id))
        for i, a in enumerate(attractions)
    ]
    session.add(selection)
    await hooks.selection_created(session, selection, extra)
    await session.commit()
    return selection


def _cost(
    city: City, profile: ProfileInput | None, hotel: Hotel | None, travelers: int = 1, nights: int = 7
) -> EstimatedCost:
    """Оценка стоимости подборки: по цене выбранного отеля (или медиане, если отель не выбран)."""
    if profile is None:  # запуск удалён — считаем всех путешественников взрослыми
        profile = ProfileInput.model_validate(
            {
                "name": "-",
                "constraints": {"month": 1, "nights": nights, "adults": max(1, travelers), "children": 0},
                "weights": {"trip_cost": 1},
                "hotel": {"weights": {"price_per_night": 1}},
            }
        )
    price = float(hotel.price_per_night_byn) if hotel is not None else None
    return EstimatedCost(**city_trip_cost(city, profile, price).rounded())


async def get_user_selection(session: AsyncSession, user: User, selection_id: int) -> Selection:
    selection = await session.scalar(
        select(Selection)
        .where(Selection.id == selection_id, Selection.user_id == user.id)
        .options(selectinload(Selection.attractions))
    )
    if selection is None:
        raise not_found("Подборка не найдена")
    return selection


async def selection_out(session: AsyncSession, selection: Selection) -> SelectionOut:
    city = await _load_city(session, selection.city_id)
    hotel = next((h for h in city.hotels if h.id == selection.hotel_id), None)
    ids = [sa.attraction_id for sa in selection.attractions]
    attractions = (
        {a.id: a for a in (await session.scalars(select(Attraction).where(Attraction.id.in_(ids)))).all()}
        if ids
        else {}
    )
    profile = None
    if selection.run_id is not None:
        run = await session.get(RecommendationRun, selection.run_id)
        profile = snapshot_to_input(run.profile_snapshot) if run else None
    return SelectionOut(
        id=selection.id,
        title=selection.title,
        city=city_short(city),
        hotel=hotel_out(hotel) if hotel else None,
        attractions=[
            SelectionAttractionOut(
                attraction=attraction_out(attractions[sa.attraction_id]),
                position=sa.position,
                match_score=None if sa.match_score is None else float(sa.match_score),
            )
            for sa in selection.attractions
            if sa.attraction_id in attractions
        ],
        month=selection.month,
        nights=selection.nights,
        travelers=selection.travelers,
        city_score=None if selection.city_score is None else float(selection.city_score),
        hotel_score=None if selection.hotel_score is None else float(selection.hotel_score),
        estimated_cost=_cost(city, profile, hotel, selection.travelers, selection.nights),
        explanation=selection.explanation,
        created_at=selection.created_at,
        run_id=selection.run_id,
    )


async def list_selections(
    session: AsyncSession, user: User, page: int, page_size: int
) -> tuple[list[SelectionShort], int]:
    total = await session.scalar(select(func.count()).select_from(Selection).where(Selection.user_id == user.id)) or 0
    rows = (
        await session.execute(
            select(Selection, City, Hotel.name)
            .join(City, City.id == Selection.city_id)
            .outerjoin(Hotel, Hotel.id == Selection.hotel_id)
            .where(Selection.user_id == user.id)
            .options(selectinload(City.country))
            .order_by(Selection.created_at.desc(), Selection.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        SelectionShort(
            id=s.id,
            title=s.title,
            city=city_ref(city),
            hotel_name=hotel_name,
            month=s.month,
            nights=s.nights,
            created_at=s.created_at,
        )
        for s, city, hotel_name in rows
    ]
    return items, total
