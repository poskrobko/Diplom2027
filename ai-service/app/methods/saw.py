"""Метод SAW — простое аддитивное взвешивание (08-diploma.md §1). Чистые функции NumPy."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

from app.methods.base import RankProblem
from app.methods.output import contrib_row, order_by, prepare, r4, row4
from app.methods.registry import register


@dataclass(frozen=True)
class SawResult:
    weights: np.ndarray  # нормализованные веса, Σ = 1
    normalized: np.ndarray  # r_ij ∈ [0, 1], m × n
    contributions: np.ndarray  # w_j × r_ij; Σ по строке = score
    scores: np.ndarray  # score_i = Σ_j w_j r_ij
    order: np.ndarray  # индексы по убыванию score, при равенстве — по id


def linear_normalize(x: np.ndarray, is_max: np.ndarray) -> np.ndarray:
    """Линейная нормализация: max — x / max_i x; min — min_i x / x.

    Нули: для min-критерия x = 0 → r = 1 (лучшее возможное значение); нулевой max-столбец → r = 0.
    """
    if np.any(x < 0):
        raise ValueError("Метод SAW требует неотрицательных значений критериев")
    col_max = x.max(axis=0)
    col_min = x.min(axis=0)
    r_max = np.divide(x, col_max, out=np.zeros_like(x), where=col_max > 0)
    r_min = np.divide(np.broadcast_to(col_min, x.shape), x, out=np.ones_like(x), where=x > 0)
    return np.where(is_max, r_max, r_min)


def saw(
    matrix: Sequence[Sequence[float]] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    directions: Sequence[str],
    ids: Sequence[Hashable] | None = None,
) -> SawResult:
    x, w, is_max = prepare(matrix, weights, directions)
    m = x.shape[0]
    keys = list(ids) if ids is not None else list(range(m))
    if len(keys) != m:
        raise ValueError("Число идентификаторов не совпадает с числом альтернатив")
    r = linear_normalize(x, is_max)
    contributions = r * w
    scores = contributions.sum(axis=1)
    return SawResult(w, r, contributions, scores, order_by(scores, keys, descending=True))


@register(
    "saw",
    name="SAW",
    description=(
        "Простое аддитивное взвешивание: значения критериев линейно приводятся к шкале 0–1 "
        "и складываются с весами; балл — взвешенная сумма."
    ),
    flag="saw",
)
def rank_saw(problem: RankProblem) -> dict:
    res = saw(problem.matrix, problem.weights, problem.directions, problem.ids)
    codes = problem.codes
    ranking = []
    for rank, i in enumerate(res.order, start=1):
        score = r4(res.scores[i])
        ranking.append(
            {
                "id": problem.ids[i],
                "rank": rank,
                "score": score,
                "normalized": row4(codes, res.normalized[i]),
                "weighted": row4(codes, res.contributions[i]),
                "contributions": contrib_row(codes, res.contributions[i], score),
            }
        )
    return {"method": "saw", "weights": row4(codes, res.weights), "ranking": ranking}
