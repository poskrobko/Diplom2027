"""Точки расширения базовых модулей (подбор, профили, подборки) для дипломных функций.

Базовые модули вызывают только эти функции. Каждая проверяет свой флаг и лениво импортирует
реализацию из app/features/<flag>/, поэтому при EDITION=coursework они ничего не меняют:
не обращаются к дипломным таблицам и не добавляют полей в ответы.
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient
from app.features.flags import feature_flags, is_enabled
from app.features.registry import enabled_methods
from app.models import PreferenceProfile, RecommendationRun, Selection, User
from app.schemas.profiles import ProfileInput
from app.services.matrix import CriterionSpec, RankRow, rank_alternatives

# --- методы ранжирования (saw, vikor) ---


def consensus_methods() -> list[str]:
    """Методы для сводного рейтинга; пусто, если ни SAW, ни VIKOR не включены."""
    flags = feature_flags()
    if not (flags.get("saw") or flags.get("vikor")):
        return []
    return [m.code for m in enabled_methods()]


async def rank_cities(
    ai: AIClient, specs: list[CriterionSpec], matrix: dict[int, dict[str, float]], user_id: int | None
) -> tuple[dict[str, float], list[RankRow], Any]:
    """Ранжирование уровня 1: TOPSIS (курсовая) или /v1/rank/consensus (основной рейтинг — TOPSIS)."""
    methods = consensus_methods()
    if not methods:
        weights, rows = await rank_alternatives(ai, "topsis", specs, matrix, user_id)
        return weights, rows, None
    from app.features.methods.service import rank_with_consensus

    return await rank_with_consensus(ai, methods, specs, matrix, user_id)


# --- веса профиля (ahp) ---


async def resolve_city_weights(
    session: AsyncSession, profile_id: int, weights: dict[str, int]
) -> tuple[dict[str, float], dict[str, Any] | None]:
    """Веса для подбора: оценки 0–5 или глобальные веса МАИ (если профиль в режиме «ahp»).
    Второе значение — сведения о МАИ для снимка профиля в запуске."""
    if not is_enabled("ahp"):
        return dict(weights), None
    from app.features.ahp.service import weights_for_run

    return await weights_for_run(session, profile_id, weights)


def hotel_weights_override(snapshot: dict[str, Any]) -> dict[str, float] | None:
    """Веса критериев отеля из МАИ, сохранённые в снимке запуска (если матрица отеля задана)."""
    if not is_enabled("ahp"):
        return None
    ahp = snapshot.get("ahp") or {}
    hotel = ahp.get("hotel")
    return {k: float(v) for k, v in hotel.items()} if hotel else None


# --- сохранение запуска и дополнения ответа ---


def run_hooks_active() -> bool:
    return bool(consensus_methods()) or is_enabled("sensitivity")


async def run_created(
    session: AsyncSession,
    run: RecommendationRun,
    specs: list[CriterionSpec],
    matrix: dict[int, dict[str, float]],
    ranking_extra: Any,
    criterion_ids: dict[str, int],
) -> None:
    """Вызывается до фиксации транзакции запуска: сохраняет результаты методов и снимок матрицы."""
    if not run_hooks_active():
        return
    await session.flush()
    if ranking_extra is not None:
        from app.features.methods.service import save_method_results

        await save_method_results(session, run.id, ranking_extra, specs, criterion_ids)
    if is_enabled("sensitivity"):
        from app.features.sensitivity.service import save_run_matrix

        save_run_matrix(session, run.id, specs, matrix)


async def run_response_extras(session: AsyncSession, run_id: int) -> dict[str, Any]:
    """Дополнительные поля ответа подбора (methods, consensus, agreement)."""
    if not consensus_methods():
        return {}
    from app.features.methods.service import run_methods_view

    return await run_methods_view(session, run_id)


# --- профили (multi_profiles) ---


async def check_profile_limit(session: AsyncSession, user: User) -> None:
    if is_enabled("multi_profiles"):
        from app.features.multi_profiles.service import check_limit

        await check_limit(session, user)


async def profile_saved(session: AsyncSession, profile: PreferenceProfile, data: ProfileInput, reason: str) -> None:
    """Каждое изменение профиля — новая версия (до фиксации транзакции)."""
    if is_enabled("multi_profiles"):
        from app.features.multi_profiles.service import add_version

        await session.flush()
        await add_version(session, profile.id, data, reason)


# --- подборки (route, profile_learning) ---


def selection_hooks_active() -> bool:
    flags = feature_flags()
    return bool(flags.get("route") or flags.get("profile_learning"))


async def selection_created(session: AsyncSession, selection: Selection, extra: dict[str, Any] | None) -> None:
    """Маршрут, переданный при сохранении подборки (до фиксации транзакции)."""
    if is_enabled("route") and extra and extra.get("route") is not None:
        from app.features.route.service import save_selection_route

        await session.flush()
        await save_selection_route(session, selection, extra["route"])


async def selection_extras(session: AsyncSession, selection: Selection) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if is_enabled("route"):
        from app.features.route.service import selection_route_view

        data["route"] = await selection_route_view(session, selection.id)
    if is_enabled("profile_learning"):
        from app.features.profile_learning.service import selection_rating_view

        data["rating"] = await selection_rating_view(session, selection.id)
    return data
