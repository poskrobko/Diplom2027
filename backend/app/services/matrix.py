"""Матрица «альтернативы × критерии» и обращение к методу МПР в ИИ-сервисе."""

from dataclasses import dataclass
from typing import Any

from app.ai_client import AIClient, AIServiceError
from app.errors import ai_unavailable
from app.schemas.profiles import ProfileInput
from app.services.constraints import CityData, estimate_trip_cost
from app.services.criteria_values import beach_value, climate_comfort
from app.services.formatting import fmt_money, fmt_number

EPS = 1e-9


@dataclass(frozen=True)
class CriterionSpec:
    code: str
    name: str
    direction: str
    weight: int  # важность 0–5 из профиля
    sort_order: int


@dataclass
class RankRow:
    id: int
    rank: int
    score: float
    normalized: dict[str, float]
    contributions: dict[str, float]


def normalized_weights(specs: list[CriterionSpec]) -> dict[str, float]:
    """w_j = weight_j / Σ weight по критериям с весом > 0."""
    total = sum(s.weight for s in specs if s.weight > 0)
    return {s.code: s.weight / total for s in specs if s.weight > 0} if total else {}


def city_value(code: str, city: CityData, profile: ProfileInput, interests: dict[int, float]) -> float:
    """Значение критерия уровня 1 для города (формулы 01-domain.md §2)."""
    c = profile.constraints
    if code == "trip_cost":
        return float(estimate_trip_cost(city, c).total)
    if code == "climate_comfort":
        return climate_comfort(city.avg_temp_c or 0.0, city.precipitation_mm or 0.0, c.preferred_climate)
    if code == "beach":
        return beach_value(city.expert_scores.get("beach", 0.0), city.sea_temp_c)
    if code == "interests_match":
        return interests.get(city.id, 0.0)
    if code == "flight_time":
        return city.flight_hours
    return city.expert_scores.get(code, 0.0)  # прочие — экспертные оценки 0–10


def display_value(code: str, value: float) -> str:
    if code in {"trip_cost", "price_per_night"}:
        return fmt_money(value)
    if code == "flight_time":
        return f"{fmt_number(value)} ч"
    if code == "distance_center":
        return f"{fmt_number(value)} км"
    if code == "stars":
        return f"{int(value)}★"
    if code == "amenities_match":
        return f"{round(value * 100)} %"
    return f"{fmt_number(value)} из 10"


async def rank_alternatives(
    ai: AIClient,
    method: str,
    specs: list[CriterionSpec],
    matrix: dict[int, dict[str, float]],
    user_id: int | None,
) -> tuple[dict[str, float], list[RankRow]]:
    """Ранжирование: 0 альтернатив — пусто; 1 — без вызова метода (score = 1); иначе — ИИ-сервис.
    Недоступность метода ранжирования → 503 ai_unavailable."""
    weights = normalized_weights(specs)
    ids = list(matrix)
    if not ids:
        return weights, []
    if len(ids) == 1:
        alt = ids[0]
        normalized = {s.code: (1.0 if abs(matrix[alt][s.code]) > EPS else 0.0) for s in specs}
        return weights, [RankRow(alt, 1, 1.0, normalized, {s.code: 0.0 for s in specs})]
    payload_criteria = [{"code": s.code, "weight": s.weight, "direction": s.direction} for s in specs]
    alternatives = [{"id": i, "values": matrix[i]} for i in ids]
    try:
        resp = await ai.rank(method, payload_criteria, alternatives, user_id=user_id)
        rows = [_parse_row(item, specs) for item in resp["ranking"]]
        weights = {k: float(v) for k, v in (resp.get("weights") or weights).items()}
    except AIServiceError as exc:
        raise ai_unavailable(
            "Интеллектуальный сервис недоступен: ранжирование невозможно, повторите попытку позже"
        ) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise ai_unavailable("Интеллектуальный сервис вернул некорректный результат ранжирования") from exc
    if {r.id for r in rows} != set(ids):
        raise ai_unavailable("Интеллектуальный сервис вернул неполный результат ранжирования")
    rows.sort(key=lambda r: r.rank)
    return weights, rows


def _parse_row(item: dict[str, Any], specs: list[CriterionSpec]) -> RankRow:
    return RankRow(
        id=int(item["id"]),
        rank=int(item["rank"]),
        score=float(item["score"]),
        normalized={s.code: float(item["normalized"][s.code]) for s in specs},
        contributions={s.code: float(item.get("contributions", {}).get(s.code, 0.0)) for s in specs},
    )


def strengths_weaknesses(
    contributions: dict[int, dict[str, float]], names: dict[str, str], limit: int = 3
) -> dict[int, tuple[list[str], list[str]]]:
    """До 3 критериев с наибольшим / наименьшим вкладом относительно среднего по кандидатам."""
    if not contributions:
        return {}
    codes = list(next(iter(contributions.values())).keys())
    n = len(contributions)
    means = {c: sum(row[c] for row in contributions.values()) / n for c in codes}
    out: dict[int, tuple[list[str], list[str]]] = {}
    for alt, row in contributions.items():
        diffs = [(row[c] - means[c], c) for c in codes]
        strong = [names[c] for d, c in sorted(diffs, key=lambda x: (-x[0], x[1])) if d > EPS][:limit]
        weak = [names[c] for d, c in sorted(diffs, key=lambda x: (x[0], x[1])) if d < -EPS][:limit]
        out[alt] = (strong, weak)
    return out
