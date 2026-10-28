"""Общие помощники дипломных модулей: разбор ответов методов и сборка результатов в формате `results`."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.features.registry import enabled_methods
from app.schemas.common import CityRef
from app.schemas.recommendations import CityResult, CriterionValue
from app.services.matrix import RankRow, display_value, strengths_weaknesses
from app.services.recommendation import _city_refs


@dataclass(frozen=True)
class CriterionMeta:
    code: str
    name: str
    direction: str
    sort_order: int


def check_method(code: str) -> str:
    """Метод должен быть включён в текущей редакции (иначе 400 method_unavailable)."""
    if code not in {m.code for m in enabled_methods()}:
        raise AppError(400, "method_unavailable", f"Метод «{code}» недоступен в этой редакции")
    return code


def parse_rank_row(item: dict[str, Any], codes: list[str]) -> RankRow:
    """Строка рейтинга ИИ-сервиса; у VIKOR и SAW «normalized» может отсутствовать — тогда 0."""
    normalized = item.get("normalized") or {}
    contributions = item.get("contributions") or {}
    return RankRow(
        id=int(item["id"]),
        rank=int(item["rank"]),
        score=float(item["score"]),
        normalized={c: float(normalized.get(c, 0.0)) for c in codes},
        contributions={c: float(contributions.get(c, 0.0)) for c in codes},
    )


async def city_refs(session: AsyncSession, ids: set[int]) -> dict[int, CityRef]:
    return await _city_refs(session, ids)


def build_city_results(
    rows: list[RankRow],
    raw: dict[int, dict[str, float]],
    weights: dict[str, float],
    criteria: list[CriterionMeta],
    refs: dict[int, CityRef],
) -> list[CityResult]:
    """Результаты в формате основного ответа подбора (значения, вклады, сильные и слабые стороны)."""
    codes = [c.code for c in sorted(criteria, key=lambda c: c.sort_order)]
    names = {c.code: c.name for c in criteria}
    sw = strengths_weaknesses({r.id: {c: r.contributions.get(c, 0.0) for c in codes} for r in rows}, names)
    results = []
    for row in sorted(rows, key=lambda r: r.rank):
        strong, weak = sw.get(row.id, ([], []))
        results.append(
            CityResult(
                rank=row.rank,
                score=round(row.score, 4),
                city=refs[row.id],
                strengths=strong,
                weaknesses=weak,
                values=[
                    CriterionValue(
                        criterion_code=c,
                        raw_value=round(raw[row.id][c], 4),
                        display_value=display_value(c, raw[row.id][c]),
                        normalized_value=round(row.normalized.get(c, 0.0), 6),
                        weight=round(weights.get(c, 0.0), 4),
                        contribution=round(row.contributions.get(c, 0.0), 6),
                    )
                    for c in codes
                ],
            )
        )
    return results
