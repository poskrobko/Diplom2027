"""Подбор уровня 2 — внутри выбранного города: ранжирование отелей (TOPSIS) и достопримечательностей."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError
from app.config import get_settings
from app.errors import AppError, not_found
from app.features import hooks
from app.models import Attraction, City, Criterion, Hotel, RecommendationRun, User
from app.schemas.profiles import ProfileInput
from app.schemas.recommendations import (
    AttractionResult,
    CityRecommendationResponse,
    CriterionValue,
    CriterionWeight,
    EstimatedCost,
    HotelResult,
)
from app.services.criteria_values import TripCost, amenities_match, attraction_score, median_price, trip_cost
from app.services.embeddings import is_up_to_date
from app.services.matrix import CriterionSpec, display_value, rank_alternatives
from app.services.presenters import attraction_out, city_short, hotel_out
from app.services.profiles import snapshot_to_input
from app.services.recommendation import METHOD, WARN_EMBED_FALLBACK, get_user_run

TOP_ATTRACTIONS = 10

WARN_NO_AMENITIES = "Желаемые удобства не указаны — критерий «Нужные удобства» не учитывается"
WARN_DEFAULT_HOTEL_CRITERIA = "Не задано ни одного применимого критерия отеля — отели сравниваются по рейтингу гостей"
WARN_ATTRACTIONS_FALLBACK = (
    "Интеллектуальный сервис не смог оценить соответствие достопримечательностей "
    "интересам — использованы категории интересов и популярность"
)
WARN_NO_HOTELS = "В городе нет отелей нужной звёздности"


@dataclass
class CityRecommendation:
    response: CityRecommendationResponse
    attraction_scores: dict[int, float] = field(default_factory=dict)  # по всем достопримечательностям
    hotel_ranked: bool = True
    city_score: float = 0.0
    city_rank: int = 0
    candidates: int = 0


async def _load_city(session: AsyncSession, city_id: int) -> City:
    city = await session.scalar(
        select(City)
        .where(City.id == city_id)
        .options(
            selectinload(City.country),
            selectinload(City.hotels).selectinload(Hotel.amenities),
            selectinload(City.attractions).selectinload(Attraction.embedding),
        )
    )
    if city is None:
        raise not_found("Город не найден")
    return city


def hotel_value(code: str, hotel: Hotel, desired_amenities: list[str]) -> float:
    """Значение критерия уровня 2 (01-domain.md §4)."""
    if code == "price_per_night":
        return float(hotel.price_per_night_usd)
    if code == "stars":
        return float(hotel.stars)
    if code == "rating":
        return float(hotel.rating)
    if code == "distance_center":
        return float(hotel.distance_center_km)
    if code == "amenities_match":
        return amenities_match([a.code for a in hotel.amenities], desired_amenities)
    raise ValueError(f"Неизвестный критерий отеля: {code}")


def city_trip_cost(city: City, profile: ProfileInput, hotel_price: float | None = None) -> TripCost:
    """Стоимость поездки; по умолчанию — по медиане цен подходящих отелей (как в критерии trip_cost)."""
    c = profile.constraints
    if hotel_price is None:
        min_stars = profile.hotel.min_stars or 1
        prices = [float(h.price_per_night_usd) for h in city.hotels if not h.is_archived and h.stars >= min_stars]
        if not prices:
            prices = [float(h.price_per_night_usd) for h in city.hotels if not h.is_archived] or [0.0]
        hotel_price = median_price(prices)
    return trip_cost(
        float(city.flight_price_usd), float(city.avg_daily_cost_usd), hotel_price, c.adults, c.children, c.nights
    )


async def recommend_in_city(
    session: AsyncSession,
    ai: AIClient,
    user: User,
    run_id: int,
    city_id: int,
    strict: bool = True,
) -> CityRecommendation:
    """strict=False — для сохранения подборки: при недоступности ранжирования не падаем с 503."""
    run: RecommendationRun = await get_user_run(session, user, run_id)
    result = next((r for r in run.results if r.city_id == city_id), None)
    if result is None:
        raise not_found("Город не входит в результаты этого подбора")
    profile = snapshot_to_input(run.profile_snapshot)
    city = await _load_city(session, city_id)
    criteria = sorted(
        (
            await session.scalars(select(Criterion).where(Criterion.level == "hotel", Criterion.is_active.is_(True)))
        ).all(),
        key=lambda c: c.sort_order,
    )
    warnings: list[str] = []

    # --- отели ---
    min_stars = profile.hotel.min_stars or 1
    hotels = [h for h in city.hotels if not h.is_archived and h.stars >= min_stars]
    desired = profile.hotel.amenities
    # Диплом: веса отеля из МАИ, если матрица отеля была задана на момент подбора.
    weights = hooks.hotel_weights_override(run.profile_snapshot) or profile.hotel_weights()
    specs = [
        CriterionSpec(c.code, c.name, c.direction, weights.get(c.code, 0), c.sort_order)
        for c in criteria
        if weights.get(c.code, 0) > 0
    ]
    if not desired and any(s.code == "amenities_match" for s in specs):
        specs = [s for s in specs if s.code != "amenities_match"]
        warnings.append(WARN_NO_AMENITIES)
    if not specs:
        rating = next((c for c in criteria if c.code == "rating"), None)
        if rating is None:
            raise AppError(400, "no_criteria", "Нет активных критериев для сравнения отелей")
        specs = [CriterionSpec(rating.code, rating.name, rating.direction, 1, rating.sort_order)]
        warnings.append(WARN_DEFAULT_HOTEL_CRITERIA)
    if not hotels:
        warnings.append(WARN_NO_HOTELS)

    matrix = {h.id: {s.code: hotel_value(s.code, h, desired) for s in specs} for h in hotels}
    hotel_ranked = True
    try:
        norm_weights, rows = await rank_alternatives(ai, METHOD, specs, matrix, user.id)
    except AppError as exc:
        if strict or exc.code != "ai_unavailable":
            raise
        hotel_ranked, rows = False, []
        total = sum(s.weight for s in specs)
        norm_weights = {s.code: s.weight / total for s in specs}
    by_id = {h.id: h for h in hotels}
    hotel_results = [
        HotelResult(
            rank=row.rank,
            score=round(row.score, 4),
            hotel=hotel_out(by_id[row.id]),
            values=[
                CriterionValue(
                    criterion_code=s.code,
                    raw_value=matrix[row.id][s.code],
                    display_value=display_value(s.code, matrix[row.id][s.code]),
                    normalized_value=round(row.normalized[s.code], 6),
                    weight=round(norm_weights[s.code], 4),
                    contribution=round(row.contributions[s.code], 6),
                )
                for s in specs
            ],
        )
        for row in rows
    ]
    hotel_criteria = [
        CriterionWeight(code=s.code, name=s.name, direction=s.direction, weight=round(norm_weights[s.code], 4))
        for s in specs
    ]

    # --- достопримечательности ---
    model = get_settings().embed_model
    attractions = [a for a in city.attractions if not a.is_archived]
    categories = set(profile.interest_categories)
    similarity: dict[int, float] | None = None
    if profile.interests_text and attractions:
        items = []
        for a in attractions:
            item: dict = {"id": a.id, "text": a.embedding_text}
            if is_up_to_date(a, a.embedding, model):
                item["vector"] = list(a.embedding.vector)  # type: ignore[union-attr]
            items.append(item)
        try:
            resp = await ai.match_items(profile.interests_text, items, user_id=user.id)
            similarity = {int(s["id"]): min(1.0, max(0.0, float(s["similarity"]))) for s in resp["scores"]}
            if resp.get("mode") == "fallback":
                warnings.append(WARN_EMBED_FALLBACK)
        except (AIServiceError, KeyError, TypeError, ValueError):
            warnings.append(WARN_ATTRACTIONS_FALLBACK)
    scored = []
    for a in attractions:
        sim = None if similarity is None else similarity.get(a.id, 0.0)
        cat = a.category.code in categories
        scored.append((attraction_score(sim, cat, a.popularity), sim, cat, a))
    scored.sort(key=lambda x: (-x[0], -x[3].popularity, x[3].id))
    attraction_results = [
        AttractionResult(
            attraction=attraction_out(a),
            score=score,
            similarity=None if sim is None else round(sim, 4),
            category_match=cat,
        )
        for score, sim, cat, a in scored[:TOP_ATTRACTIONS]
    ]

    cost = city_trip_cost(city, profile).rounded()
    response = CityRecommendationResponse(
        city=city_short(city),
        hotels=hotel_results,
        hotel_criteria=hotel_criteria,
        attractions=attraction_results,
        estimated_cost=EstimatedCost(**cost),
        warnings=warnings,
    )
    return CityRecommendation(
        response=response,
        attraction_scores={a.id: score for score, _, _, a in scored},
        hotel_ranked=hotel_ranked,
        city_score=float(result.score),
        city_rank=result.rank,
        candidates=len(run.results),
    )
