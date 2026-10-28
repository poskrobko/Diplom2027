"""Подбор уровня 1: фильтрация городов, расчёт критериев, ранжирование, сохранение запуска.

Ответ всегда строится из сохранённых в БД данных (build_run_response) — так POST и повторный
GET /api/recommendations/{run_id} возвращают одно и то же.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai_client import AIClient, AIServiceError
from app.config import get_settings
from app.errors import AppError, not_found
from app.features import hooks
from app.features.registry import method_name
from app.models import (
    Attraction,
    City,
    Country,
    Criterion,
    RecommendationRun,
    RunExclusion,
    RunResult,
    RunResultCriterion,
    User,
)
from app.schemas.common import CityRef, CountryRef
from app.schemas.profiles import ProfileInput
from app.schemas.recommendations import (
    CityResult,
    CriterionValue,
    CriterionWeight,
    ExcludedCity,
    RecommendationResponse,
    RunShort,
)
from app.services.constraints import AttractionData, CityData, find_exclusion
from app.services.criteria_values import category_share
from app.services.embeddings import is_up_to_date
from app.services.explanation import RankedCity, level1_explanation
from app.services.matrix import (
    CriterionSpec,
    city_value,
    display_value,
    normalized_weights,
    strengths_weaknesses,
)
from app.services.profiles import (
    get_user_profile,
    load_reference_maps,
    make_snapshot,
    profile_to_input,
    snapshot_public,
    snapshot_to_input,
)

METHOD = "topsis"

WARN_EMBED_FALLBACK = (
    "Модель эмбеддингов недоступна: соответствие интересам оценено упрощённо, по совпадению ключевых слов"
)
WARN_INTERESTS_BY_CATEGORIES = (
    "Интеллектуальный сервис не смог оценить соответствие интересам — "
    "критерий рассчитан по выбранным категориям интересов"
)
WARN_INTERESTS_DROPPED = (
    "Интеллектуальный сервис не смог оценить соответствие интересам, а категории "
    "интересов не выбраны — критерий «Соответствие интересам» не учитывается"
)
WARN_NO_INTERESTS = "Интересы не указаны — критерий «Соответствие интересам» не учитывается"


# --- загрузка данных ---


async def load_city_data(session: AsyncSession, profile: ProfileInput) -> list[CityData]:
    month = profile.constraints.month
    min_stars = profile.hotel.min_stars or 1
    model = get_settings().embed_model
    cities = (
        await session.scalars(
            select(City)
            .options(
                selectinload(City.country),
                selectinload(City.climate),
                selectinload(City.scores),
                selectinload(City.hotels),
                selectinload(City.attractions).selectinload(Attraction.embedding),
            )
            .order_by(City.id)
        )
    ).all()
    result: list[CityData] = []
    for city in cities:
        climate = next((c for c in city.climate if c.month == month), None)
        attractions = [
            AttractionData(
                id=a.id,
                name=a.name,
                category_code=a.category.code,
                popularity=a.popularity,
                text=a.embedding_text,
                vector=list(a.embedding.vector) if is_up_to_date(a, a.embedding, model) else None,
            )
            for a in city.attractions
            if not a.is_archived
        ]
        result.append(
            CityData(
                id=city.id,
                name=city.name,
                country_id=city.country_id,
                country_name=city.country.name,
                visa_regime=city.country.visa_regime,
                is_archived=city.is_archived or city.country.is_archived,
                flight_hours=float(city.flight_hours),
                flight_price_usd=float(city.flight_price_usd),
                avg_daily_cost_usd=float(city.avg_daily_cost_usd),
                avg_temp_c=None if climate is None else float(climate.avg_temp_c),
                precipitation_mm=None if climate is None else float(climate.precipitation_mm),
                sea_temp_c=None if climate is None or climate.sea_temp_c is None else float(climate.sea_temp_c),
                expert_scores={s.criterion.code: float(s.value) for s in city.scores},
                hotel_prices=[
                    float(h.price_per_night_usd) for h in city.hotels if not h.is_archived and h.stars >= min_stars
                ],
                attractions=attractions,
            )
        )
    return result


def attraction_items(attractions: list[AttractionData]) -> list[dict]:
    """Элементы для /v1/match/*: актуальный вектор, если есть, и текст (для векторизации на лету)."""
    items = []
    for a in attractions:
        item: dict = {"id": a.id, "text": a.text}
        if a.vector is not None:
            item["vector"] = a.vector
        items.append(item)
    return items


async def compute_interest_values(
    ai: AIClient, profile: ProfileInput, candidates: list[CityData], user_id: int | None
) -> tuple[dict[int, float] | None, list[str]]:
    """Значения interests_match (0–10) или None, если критерий исключается; плюс предупреждения."""
    text, categories = profile.interests_text, profile.interest_categories

    def by_categories() -> dict[int, float]:
        return {c.id: category_share([a.category_code for a in c.attractions], categories) for c in candidates}

    if not text:
        return (by_categories(), []) if categories else (None, [WARN_NO_INTERESTS])
    groups = [{"id": c.id, "items": attraction_items(c.attractions)} for c in candidates]
    try:
        resp = await ai.match_groups(text, groups, top_k=3, user_id=user_id)
        scores = {int(s["id"]): float(s["score"]) for s in resp["scores"]}
    except (AIServiceError, KeyError, TypeError, ValueError):
        return (by_categories(), [WARN_INTERESTS_BY_CATEGORIES]) if categories else (None, [WARN_INTERESTS_DROPPED])
    values = {c.id: round(10.0 * min(1.0, max(0.0, scores.get(c.id, 0.0))), 4) for c in candidates}
    return values, ([WARN_EMBED_FALLBACK] if resp.get("mode") == "fallback" else [])


def _missing_scores_warnings(candidates: list[CityData], specs: list[CriterionSpec]) -> list[str]:
    warnings = []
    for spec in specs:
        if spec.code not in {"beach", "culture", "nature", "gastronomy", "nightlife", "safety", "family_friendly"}:
            continue
        missing = [c.name for c in candidates if spec.code not in c.expert_scores]
        if missing:
            warnings.append(f"Нет экспертной оценки «{spec.name}» для: {', '.join(missing)} — принято значение 0")
    return warnings


# --- запуск подбора ---


async def run_recommendation(
    session: AsyncSession, ai: AIClient, user: User, profile_id: int
) -> RecommendationResponse:
    profile_row = await get_user_profile(session, user, profile_id)
    maps = await load_reference_maps(session)
    profile = profile_to_input(profile_row, maps)
    # Диплом: при weight_mode = ahp — глобальные веса МАИ вместо оценок 0–5.
    weights, ahp_snapshot = await hooks.resolve_city_weights(session, profile_row.id, profile.city_weights())

    cities = await load_city_data(session, profile)
    candidates: list[CityData] = []
    exclusions: list[tuple[CityData, str, str]] = []
    for city in cities:
        exclusion = find_exclusion(city, profile.constraints)
        if exclusion is None:
            candidates.append(city)
        elif exclusion.code != "archived":  # архивные города пользователю не показываются
            exclusions.append((city, exclusion.code, exclusion.text))

    specs = [
        CriterionSpec(c.code, c.name, c.direction, weights.get(c.code, 0), c.sort_order)
        for c in sorted(maps.criteria.values(), key=lambda c: c.sort_order)
        if c.level == "city" and c.is_active and weights.get(c.code, 0) > 0
    ]
    warnings: list[str] = []
    interests: dict[int, float] = {}
    if candidates and any(s.code == "interests_match" for s in specs):
        values, interest_warnings = await compute_interest_values(ai, profile, candidates, user.id)
        warnings += interest_warnings
        if values is None:
            specs = [s for s in specs if s.code != "interests_match"]
        else:
            interests = values
    if candidates and not specs:
        raise AppError(
            400,
            "no_criteria",
            "Не осталось критериев для сравнения: укажите важность "
            "хотя бы одного критерия, кроме соответствия интересам",
        )
    warnings += _missing_scores_warnings(candidates, specs)

    matrix = {c.id: {s.code: city_value(s.code, c, profile, interests) for s in specs} for c in candidates}
    # Курсовая — TOPSIS; диплом с SAW/VIKOR — сводный рейтинг, основной рейтинг ответа — TOPSIS.
    norm_weights, rows, ranking_extra = await hooks.rank_cities(ai, specs, matrix, user.id)

    snapshot = make_snapshot(profile_row.id, profile)
    if ahp_snapshot is not None:
        snapshot["ahp"] = ahp_snapshot
    run = RecommendationRun(
        user_id=user.id,
        profile_id=profile_row.id,
        method=METHOD,
        edition=get_settings().edition,
        profile_snapshot=snapshot,
        warnings=warnings,
    )
    run.exclusions = [RunExclusion(city_id=c.id, reason_code=code, reason_text=text) for c, code, text in exclusions]
    run.results = []
    for row in rows:
        result = RunResult(city_id=row.id, rank=row.rank, score=round(row.score, 4))
        result.criteria = [
            RunResultCriterion(
                criterion_id=maps.criteria[s.code].id,
                raw_value=round(matrix[row.id][s.code], 4),
                normalized_value=round(row.normalized[s.code], 6),
                weight=round(norm_weights[s.code], 4),
                contribution=round(row.contributions[s.code], 6),
            )
            for s in specs
        ]
        run.results.append(result)
    session.add(run)
    await hooks.run_created(
        session, run, specs, matrix, ranking_extra, {s.code: maps.criteria[s.code].id for s in specs}
    )
    await session.commit()
    return await build_run_response(session, run.id)


# --- ответ по сохранённому запуску ---


async def get_user_run(session: AsyncSession, user: User, run_id: int) -> RecommendationRun:
    run = await session.scalar(
        select(RecommendationRun)
        .where(RecommendationRun.id == run_id, RecommendationRun.user_id == user.id)
        .options(
            selectinload(RecommendationRun.results).selectinload(RunResult.criteria),
            selectinload(RecommendationRun.exclusions),
        )
    )
    if run is None:
        raise not_found("Запуск подбора не найден")
    return run


async def _city_refs(session: AsyncSession, ids: set[int]) -> dict[int, CityRef]:
    if not ids:
        return {}
    rows = (
        await session.execute(
            select(City.id, City.name, Country.id, Country.name).join(Country).where(City.id.in_(ids))
        )
    ).all()
    return {
        cid: CityRef(id=cid, name=name, country=CountryRef(id=co_id, name=co_name))
        for cid, name, co_id, co_name in rows
    }


async def build_run_response(session: AsyncSession, run_id: int, user: User | None = None) -> RecommendationResponse:
    stmt = (
        select(RecommendationRun)
        .where(RecommendationRun.id == run_id)
        .options(
            selectinload(RecommendationRun.results).selectinload(RunResult.criteria),
            selectinload(RecommendationRun.exclusions),
        )
    )
    if user is not None:
        stmt = stmt.where(RecommendationRun.user_id == user.id)
    run = await session.scalar(stmt)
    if run is None:
        raise not_found("Запуск подбора не найден")

    criteria_by_id = {c.id: c for c in (await session.scalars(select(Criterion))).all()}
    refs = await _city_refs(session, {r.city_id for r in run.results} | {e.city_id for e in run.exclusions})
    profile = snapshot_to_input(run.profile_snapshot)

    used_ids = sorted(
        {rc.criterion_id for r in run.results for rc in r.criteria}, key=lambda i: criteria_by_id[i].sort_order
    )
    if used_ids:
        weight_of = {rc.criterion_id: float(rc.weight) for rc in run.results[0].criteria}
        criteria = [
            CriterionWeight(
                code=criteria_by_id[i].code,
                name=criteria_by_id[i].name,
                direction=criteria_by_id[i].direction,
                weight=weight_of[i],
            )
            for i in used_ids
        ]
    else:  # кандидатов нет — показываем веса профиля
        by_code = {c.code: c for c in criteria_by_id.values()}
        weights = profile.city_weights()
        specs = [
            CriterionSpec(c.code, c.name, c.direction, weights.get(c.code, 0), c.sort_order)
            for c in sorted(by_code.values(), key=lambda c: c.sort_order)
            if c.level == "city" and c.is_active and weights.get(c.code, 0) > 0
        ]
        norm = normalized_weights(specs)
        criteria = [
            CriterionWeight(code=s.code, name=s.name, direction=s.direction, weight=round(norm[s.code], 4))
            for s in specs
        ]

    names = {c.code: c.name for c in criteria}
    contributions = {
        r.city_id: {criteria_by_id[rc.criterion_id].code: float(rc.contribution) for rc in r.criteria}
        for r in run.results
    }
    sw = strengths_weaknesses(contributions, names)

    results: list[CityResult] = []
    ranked: list[RankedCity] = []
    for r in sorted(run.results, key=lambda r: r.rank):
        values = sorted(r.criteria, key=lambda rc: criteria_by_id[rc.criterion_id].sort_order)
        strong, weak = sw.get(r.city_id, ([], []))
        results.append(
            CityResult(
                rank=r.rank,
                score=float(r.score),
                city=refs[r.city_id],
                strengths=strong,
                weaknesses=weak,
                values=[
                    CriterionValue(
                        criterion_code=criteria_by_id[rc.criterion_id].code,
                        raw_value=float(rc.raw_value),
                        display_value=display_value(criteria_by_id[rc.criterion_id].code, float(rc.raw_value)),
                        normalized_value=float(rc.normalized_value),
                        weight=float(rc.weight),
                        contribution=float(rc.contribution),
                    )
                    for rc in values
                ],
            )
        )
        cost = next((float(rc.raw_value) for rc in values if criteria_by_id[rc.criterion_id].code == "trip_cost"), None)
        ranked.append(
            RankedCity(refs[r.city_id].name, refs[r.city_id].country.name, float(r.score), strong, weak, cost)
        )

    excluded = [
        ExcludedCity(city=refs[e.city_id], reason_code=e.reason_code, reason_text=e.reason_text)
        for e in sorted(run.exclusions, key=lambda e: refs[e.city_id].name)
    ]
    explanation = level1_explanation(
        ranked, [e.reason_text for e in excluded], method_name(run.method), len(results) + len(excluded)
    )
    return RecommendationResponse(
        run_id=run.id,
        method=run.method,
        method_name=method_name(run.method),
        created_at=run.created_at,
        profile=snapshot_public(run.profile_snapshot),
        criteria=criteria,
        results=results,
        excluded=excluded,
        explanation=explanation,
        explanation_mode="template",
        warnings=list(run.warnings or []),
    )


async def list_runs(session: AsyncSession, user: User, page: int, page_size: int) -> tuple[list[RunShort], int]:
    total = (
        await session.scalar(
            select(func.count()).select_from(RecommendationRun).where(RecommendationRun.user_id == user.id)
        )
        or 0
    )
    runs = (
        await session.scalars(
            select(RecommendationRun)
            .where(RecommendationRun.user_id == user.id)
            .options(selectinload(RecommendationRun.results))
            .order_by(RecommendationRun.created_at.desc(), RecommendationRun.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    tops = {run.id: next((r.city_id for r in run.results if r.rank == 1), None) for run in runs}
    refs = await _city_refs(session, {cid for cid in tops.values() if cid is not None})
    items = [
        RunShort(
            run_id=run.id,
            created_at=run.created_at,
            method=run.method,
            profile_name=str(run.profile_snapshot.get("name", "")),
            top_city=refs.get(tops[run.id]) if tops[run.id] else None,
        )
        for run in runs
    ]
    return items, total
