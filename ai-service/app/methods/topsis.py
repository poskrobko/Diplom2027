"""Метод TOPSIS (01-domain.md §7). Чистые функции NumPy, без зависимостей от веб-слоя."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

from app.methods.base import RankProblem, sort_key
from app.methods.registry import register


@dataclass(frozen=True)
class TopsisResult:
    weights: np.ndarray  # нормализованные веса, Σ = 1
    normalized: np.ndarray  # r_ij, m × n
    weighted: np.ndarray  # v_ij, m × n
    ideal: np.ndarray  # A+
    anti_ideal: np.ndarray  # A−
    d_plus: np.ndarray
    d_minus: np.ndarray
    closeness: np.ndarray  # C_i
    utility: np.ndarray  # u_ij — min-max полезность с учётом направления, m × n
    contributions: np.ndarray  # вклад критерия, m × n; Σ по строке = closeness
    order: np.ndarray  # индексы альтернатив по убыванию C_i


def normalize_weights(weights: Sequence[float] | np.ndarray) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    if w.ndim != 1 or w.size == 0:
        raise ValueError("Нужен хотя бы один критерий")
    if not np.all(np.isfinite(w)) or np.any(w < 0):
        raise ValueError("Веса должны быть неотрицательными числами")
    total = w.sum()
    if total <= 0:
        raise ValueError("Хотя бы один критерий должен иметь вес больше 0")
    return w / total


def topsis(
    matrix: Sequence[Sequence[float]] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    directions: Sequence[str],
    ids: Sequence[Hashable] | None = None,
) -> TopsisResult:
    x = np.asarray(matrix, dtype=float)
    if x.ndim != 2 or x.shape[0] == 0:
        raise ValueError("Матрица альтернатив пуста")
    m, n = x.shape
    if len(directions) != n:
        raise ValueError("Число направлений не совпадает с числом критериев")
    if any(d not in ("min", "max") for d in directions):
        raise ValueError("Направление критерия — только min или max")
    if not np.all(np.isfinite(x)):
        raise ValueError("Значения критериев должны быть конечными числами")
    w = normalize_weights(weights)
    if w.size != n:
        raise ValueError("Число весов не совпадает с числом критериев")
    is_max = np.array([d == "max" for d in directions])

    # 1. Векторная нормализация; нулевой столбец → 0.
    norms = np.sqrt((x**2).sum(axis=0))
    r = np.divide(x, norms, out=np.zeros_like(x), where=norms > 0)
    # 2. Взвешивание.
    v = r * w
    # 3. Идеальное и антиидеальное решения.
    ideal = np.where(is_max, v.max(axis=0), v.min(axis=0))
    anti = np.where(is_max, v.min(axis=0), v.max(axis=0))
    # 4. Евклидовы расстояния.
    d_plus = np.sqrt(((v - ideal) ** 2).sum(axis=1))
    d_minus = np.sqrt(((v - anti) ** 2).sum(axis=1))
    # 5. Близость к идеалу; знаменатель 0 → 0, единственная альтернатива → 1.
    denom = d_plus + d_minus
    c = np.divide(d_minus, denom, out=np.zeros(m), where=denom > 0)
    if m == 1:
        c = np.ones(1)

    # Разложение балла (01-domain.md §7): C_i распределяется между критериями пропорционально
    # взвешенной min-max полезности s_ij = w_j × u_ij, поэтому Σ_j вкладов = C_i в точности.
    r_min, r_max = r.min(axis=0), r.max(axis=0)
    span = r_max - r_min
    frac_up = np.divide(r - r_min, span, out=np.ones_like(r), where=span > 0)
    frac_down = np.divide(r_max - r, span, out=np.ones_like(r), where=span > 0)
    utility = np.where(is_max, frac_up, frac_down)  # u_ij = 1 при равных границах
    s = w * utility
    s_total = s.sum(axis=1, keepdims=True)
    share = np.divide(s, s_total, out=np.broadcast_to(w, s.shape).copy(), where=s_total > 0)
    contributions = c[:, None] * share

    # 6. Ранжирование по убыванию C_i, при равенстве — по id.
    keys = list(ids) if ids is not None else list(range(m))
    if len(keys) != m:
        raise ValueError("Число идентификаторов не совпадает с числом альтернатив")
    order = np.array(sorted(range(m), key=lambda i: (-round(float(c[i]), 12), sort_key(keys[i]))), dtype=int)

    return TopsisResult(
        weights=w,
        normalized=r,
        weighted=v,
        ideal=ideal,
        anti_ideal=anti,
        d_plus=d_plus,
        d_minus=d_minus,
        closeness=c,
        utility=utility,
        contributions=contributions,
        order=order,
    )


def _r(value: float) -> float:
    return round(float(value), 4)


@register(
    "topsis",
    name="TOPSIS",
    description=(
        "Метод близости к идеальному решению: альтернатива тем лучше, чем ближе она к идеальному "
        "варианту и дальше от наихудшего по всем критериям с учётом весов."
    ),
    flag=None,
)
def rank_topsis(problem: RankProblem) -> dict:
    res = topsis(problem.matrix, problem.weights, problem.directions, problem.ids)
    codes = problem.codes

    def row(arr: np.ndarray) -> dict[str, float]:
        return {code: _r(arr[j]) for j, code in enumerate(codes)}

    def contrib_row(arr: np.ndarray, score: float) -> dict[str, float]:
        # После округления до 4 знаков сумма вкладов должна совпадать с округлённым score:
        # остаток округления относится на наибольший вклад.
        out = row(arr)
        diff = round(score - sum(out.values()), 4)
        if diff and out:
            top = max(out, key=lambda k: out[k])
            out[top] = round(out[top] + diff, 4)
        return out

    ranking = []
    for rank, i in enumerate(res.order, start=1):
        ranking.append(
            {
                "id": problem.ids[i],
                "rank": rank,
                "score": _r(res.closeness[i]),
                "normalized": row(res.normalized[i]),
                "weighted": row(res.weighted[i]),
                "contributions": contrib_row(res.contributions[i], _r(res.closeness[i])),
                "d_plus": _r(res.d_plus[i]),
                "d_minus": _r(res.d_minus[i]),
            }
        )
    return {
        "method": "topsis",
        "weights": row(res.weights),
        "ranking": ranking,
        "ideal": row(res.ideal),
        "anti_ideal": row(res.anti_ideal),
    }
