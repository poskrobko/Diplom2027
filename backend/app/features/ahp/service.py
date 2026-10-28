"""Попарные сравнения — МАИ (контракт 08 §2). Веса и CR считает ИИ-сервис (/v1/ahp/weights).

Хранение: верхний треугольник матриц (profile_ahp_comparisons), локальные веса (profile_ahp_results),
итог согласованности и показатели матриц (profile_ahp_status). Глобальный вес критерия выводится
как «вес группы × локальный вес» и отдельно не хранится.
"""

from fractions import Fraction
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, AIServiceError
from app.errors import AppError, ai_unavailable, validation_failed
from app.models import Criterion, User
from app.models.diploma import ProfileAhpComparison, ProfileAhpResult, ProfileAhpStatus, profile_weight_mode
from app.services.profiles import get_user_profile

GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("cost", "Стоимость и дорога", ("trip_cost", "flight_time")),
    ("climate", "Климат и море", ("climate_comfort", "beach")),
    ("impressions", "Впечатления", ("culture", "nature", "gastronomy", "nightlife", "interests_match")),
    ("comfort", "Безопасность и комфорт", ("safety", "family_friendly")),
)
HOTEL_ITEMS = ("price_per_night", "stars", "rating", "distance_center", "amenities_match")
MATRIX_NAMES = {
    "groups": "Группы критериев",
    **{code: name for code, name, _ in GROUPS},
    "hotel": "Критерии отеля",
}
CITY_MATRICES = ("groups", *(code for code, _, _ in GROUPS))
CR_LIMIT = 0.10

# Шкала Саати: 1/9 … 1/2, 1, 2 … 9.
SAATY = sorted({Fraction(1, k) for k in range(1, 10)} | {Fraction(k) for k in range(1, 10)})


def inconsistent() -> AppError:
    return AppError(400, "ahp_inconsistent", "Попарные сравнения несогласованы — исправьте отмеченные пары")


class MatrixInput(BaseModel):
    code: str
    items: list[str] | None = None
    upper: list[list[float]]


class AhpInput(BaseModel):
    matrices: list[MatrixInput] = Field(min_length=1, max_length=6)


class WeightModeInput(BaseModel):
    mode: Literal["direct", "ahp"]


def matrix_items(code: str) -> tuple[str, ...]:
    if code == "groups":
        return tuple(g for g, _, _ in GROUPS)
    if code == "hotel":
        return HOTEL_ITEMS
    return next(items for g, _, items in GROUPS if g == code)


def hierarchy() -> dict[str, Any]:
    return {"groups": {g: list(items) for g, _, items in GROUPS}}


def to_saaty(value: float) -> Fraction | None:
    """Ближайшее значение шкалы Саати, если число ему соответствует (допуск 0,5 %)."""
    if value <= 0:
        return None
    best = min(SAATY, key=lambda s: abs(float(s) - value))
    return best if abs(float(best) - value) <= 0.005 * float(best) + 1e-4 else None


async def _names(session: AsyncSession) -> dict[str, str]:
    names = {c.code: c.name for c in (await session.scalars(select(Criterion))).all()}
    names.update({code: name for code, name, _ in GROUPS})
    return names


async def get_weight_mode(session: AsyncSession, profile_id: int) -> str:
    mode = await session.scalar(select(profile_weight_mode.c.weight_mode).where(profile_weight_mode.c.id == profile_id))
    return mode or "direct"


async def set_weight_mode(session: AsyncSession, profile_id: int, mode: str) -> None:
    await session.execute(
        update(profile_weight_mode).where(profile_weight_mode.c.id == profile_id).values(weight_mode=mode)
    )


def _validate(body: AhpInput) -> dict[str, list[list[Fraction]]]:
    """Проверка набора матриц: коды, порядок элементов, размер треугольника, шкала Саати."""
    fields: dict[str, str] = {}
    result: dict[str, list[list[Fraction]]] = {}
    for i, m in enumerate(body.matrices):
        if m.code not in MATRIX_NAMES:
            fields[f"matrices.{i}.code"] = "Неизвестная матрица"
            continue
        if m.code in result:
            fields[f"matrices.{i}.code"] = "Матрица указана дважды"
            continue
        items = matrix_items(m.code)
        if m.items is not None and list(m.items) != list(items):
            fields[f"matrices.{i}.items"] = "Порядок элементов должен совпадать с иерархией: " + ", ".join(items)
            continue
        n = len(items)
        if len(m.upper) != n - 1 or any(len(row) != n - 1 - r for r, row in enumerate(m.upper)):
            fields[f"matrices.{i}.upper"] = f"Ожидается верхний треугольник матрицы {n}×{n}"
            continue
        rows: list[list[Fraction]] = []
        for r, row in enumerate(m.upper):
            converted = []
            for c, value in enumerate(row):
                s = to_saaty(value)
                if s is None:
                    fields[f"matrices.{i}.upper.{r}.{c}"] = "Значение должно быть по шкале Саати (1/9 … 1 … 9)"
                    s = Fraction(1)
                converted.append(s)
            rows.append(converted)
        result[m.code] = rows
    missing = [code for code in CITY_MATRICES if code not in result]
    if missing and not fields:
        fields["matrices"] = "Не заполнены матрицы: " + ", ".join(MATRIX_NAMES[c] for c in missing)
    if fields:
        raise validation_failed(fields)
    return result


def _payload(code: str, upper: list[list[Fraction]]) -> dict[str, Any]:
    return {"code": code, "items": list(matrix_items(code)), "upper": [[float(v) for v in row] for row in upper]}


def _parse_matrix(data: dict[str, Any]) -> dict[str, Any]:
    weights = {k: float(v) for k, v in data["weights"].items()}
    return {
        "code": data["code"],
        "weights": weights,
        "lambda_max": float(data.get("lambda_max", 0.0)),
        "ci": float(data.get("ci", 0.0)),
        "cr": float(data.get("cr", 0.0)),
        "consistent": bool(data.get("consistent", float(data.get("cr", 0.0)) <= CR_LIMIT)),
        "suggestion": data.get("suggestion"),
    }


async def save_ahp(session: AsyncSession, ai: AIClient, user: User, profile_id: int, body: AhpInput) -> dict[str, Any]:
    await get_user_profile(session, user, profile_id)
    matrices = _validate(body)
    city = [_payload(code, matrices[code]) for code in CITY_MATRICES]
    try:
        resp = await ai.ahp_weights(city, hierarchy(), user_id=user.id)
        parsed = [_parse_matrix(m) for m in resp["matrices"]]
        if "hotel" in matrices:  # матрица отеля не входит в иерархию города — отдельный расчёт
            hotel = await ai.ahp_weights([_payload("hotel", matrices["hotel"])], {"groups": {}}, user_id=user.id)
            parsed += [_parse_matrix(m) for m in hotel["matrices"] if m.get("code") == "hotel"]
    except AIServiceError as exc:
        raise ai_unavailable(
            "Интеллектуальный сервис недоступен: веса МАИ не рассчитаны, повторите попытку позже"
        ) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise ai_unavailable("Интеллектуальный сервис вернул некорректный результат МАИ") from exc
    if {m["code"] for m in parsed} != set(matrices):
        raise ai_unavailable("Интеллектуальный сервис вернул неполный результат МАИ")

    await session.execute(delete(ProfileAhpComparison).where(ProfileAhpComparison.profile_id == profile_id))
    await session.execute(delete(ProfileAhpResult).where(ProfileAhpResult.profile_id == profile_id))
    for code, upper in matrices.items():
        items = matrix_items(code)
        for r, row in enumerate(upper):
            for c, value in enumerate(row):
                session.add(
                    ProfileAhpComparison(
                        profile_id=profile_id,
                        matrix_code=code,
                        row_code=items[r],
                        col_code=items[r + 1 + c],
                        value=round(float(value), 5),
                    )
                )
    for m in parsed:
        for item, weight in m["weights"].items():
            session.add(
                ProfileAhpResult(
                    profile_id=profile_id, matrix_code=m["code"], item_code=item, weight=round(min(1.0, weight), 6)
                )
            )
    status = await session.get(ProfileAhpStatus, profile_id)
    details = [{k: v for k, v in m.items() if k != "weights"} for m in parsed]
    cr_max = round(max(m["cr"] for m in parsed), 4)
    consistent = all(m["consistent"] for m in parsed)
    if status is None:
        session.add(ProfileAhpStatus(profile_id=profile_id, cr_max=cr_max, consistent=consistent, matrices=details))
    else:
        status.cr_max, status.consistent, status.matrices = cr_max, consistent, details  # type: ignore[assignment]
        status.updated_at = func.now()  # type: ignore[assignment]
    await session.commit()
    return await ahp_view(session, user, profile_id)


async def _load(session: AsyncSession, profile_id: int):
    comparisons = (
        await session.scalars(select(ProfileAhpComparison).where(ProfileAhpComparison.profile_id == profile_id))
    ).all()
    results = (await session.scalars(select(ProfileAhpResult).where(ProfileAhpResult.profile_id == profile_id))).all()
    status = await session.get(ProfileAhpStatus, profile_id, populate_existing=True)
    return comparisons, results, status


def global_weights(results) -> dict[str, float]:
    local: dict[str, dict[str, float]] = {}
    for r in results:
        local.setdefault(r.matrix_code, {})[r.item_code] = float(r.weight)
    groups = local.get("groups", {})
    return {
        item: round(groups.get(g, 0.0) * local.get(g, {}).get(item, 0.0), 6) for g, _, items in GROUPS for item in items
    }


async def ahp_view(session: AsyncSession, user: User, profile_id: int) -> dict[str, Any]:
    """Сохранённые сравнения и результат или пустой шаблон с иерархией и названиями."""
    await get_user_profile(session, user, profile_id)
    names = await _names(session)
    comparisons, results, status = await _load(session, profile_id)
    values = {(c.matrix_code, c.row_code, c.col_code): float(c.value) for c in comparisons}
    weights: dict[str, dict[str, float]] = {}
    for r in results:
        weights.setdefault(r.matrix_code, {})[r.item_code] = float(r.weight)
    details = {m["code"]: m for m in (status.matrices if status else [])}
    matrices = []
    for code in (*CITY_MATRICES, "hotel"):
        items = matrix_items(code)
        saved = code in weights
        upper = (
            [
                [values.get((code, items[r], items[c]), 1.0) for c in range(r + 1, len(items))]
                for r in range(len(items) - 1)
            ]
            if saved
            else None
        )
        info = details.get(code, {})
        suggestion = info.get("suggestion")
        if suggestion:
            suggestion = {
                **suggestion,
                "row_name": names.get(suggestion.get("row"), suggestion.get("row")),
                "col_name": names.get(suggestion.get("col"), suggestion.get("col")),
            }
        matrices.append(
            {
                "code": code,
                "name": MATRIX_NAMES[code],
                "required": code != "hotel",
                "items": list(items),
                "item_names": {i: names.get(i, i) for i in items},
                "upper": upper,
                "weights": weights.get(code),
                "lambda_max": info.get("lambda_max"),
                "ci": info.get("ci"),
                "cr": info.get("cr"),
                "consistent": info.get("consistent"),
                "suggestion": suggestion,
            }
        )
    gw = global_weights(results) if status else None
    return {
        "profile_id": profile_id,
        "weight_mode": await get_weight_mode(session, profile_id),
        "hierarchy": {
            "groups": [
                {"code": g, "name": name, "criteria": [{"code": c, "name": names.get(c, c)} for c in items]}
                for g, name, items in GROUPS
            ]
        },
        "matrices": matrices,
        "global_weights": gw,
        "criteria": None
        if gw is None
        else [
            {"code": c, "name": names.get(c, c), "group": g, "weight": gw[c]} for g, _, items in GROUPS for c in items
        ],
        "cr_max": None if status is None else float(status.cr_max),
        "consistent": None if status is None else status.consistent,
        "updated_at": None if status is None else status.updated_at.isoformat(),
    }


async def change_weight_mode(session: AsyncSession, user: User, profile_id: int, mode: str) -> dict[str, Any]:
    await get_user_profile(session, user, profile_id)
    if mode == "ahp" and await session.get(ProfileAhpStatus, profile_id) is None:
        raise AppError(400, "ahp_missing", "Сначала заполните попарные сравнения")
    await set_weight_mode(session, profile_id, mode)
    await session.commit()
    return {"profile_id": profile_id, "weight_mode": mode}


async def weights_for_run(
    session: AsyncSession, profile_id: int, weights: dict[str, int]
) -> tuple[dict[str, float], dict[str, Any] | None]:
    """Веса для подбора. Режим «ahp» — только если все матрицы согласованы (иначе 400 ahp_inconsistent)."""
    if await get_weight_mode(session, profile_id) != "ahp":
        return dict(weights), None
    _, results, status = await _load(session, profile_id)
    if status is None or not status.consistent:
        raise inconsistent()
    city = global_weights(results)
    hotel = {r.item_code: float(r.weight) for r in results if r.matrix_code == "hotel"} or None
    return city, {"city": city, "hotel": hotel, "cr_max": float(status.cr_max)}


async def copy_ahp(session: AsyncSession, source_id: int, target_id: int) -> None:
    """Копия сравнений, результатов и режима весов (дублирование профиля)."""
    comparisons, results, status = await _load(session, source_id)
    for c in comparisons:
        session.add(
            ProfileAhpComparison(
                profile_id=target_id, matrix_code=c.matrix_code, row_code=c.row_code, col_code=c.col_code, value=c.value
            )
        )
    for r in results:
        session.add(
            ProfileAhpResult(profile_id=target_id, matrix_code=r.matrix_code, item_code=r.item_code, weight=r.weight)
        )
    if status is not None:
        session.add(
            ProfileAhpStatus(
                profile_id=target_id, cr_max=status.cr_max, consistent=status.consistent, matrices=status.matrices
            )
        )
    await set_weight_mode(session, target_id, await get_weight_mode(session, source_id))
