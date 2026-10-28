"""Анализ чувствительности ранжирования к весам критериев (08-diploma.md §3).

Для каждого критерия k с весом > 0 вес w_k' пробегает отрезок [0, 1], остальные веса пересчитываются
пропорционально: w_j' = w_j (1 − w_k') / (1 − w_k). Находится интервал [low, high] вокруг текущего веса,
в котором лидер не меняется: сначала проход по сетке с шагом step от текущего веса наружу, затем
уточнение бисекцией между последней точкой «тот же лидер» и первой точкой «другой лидер».
Границы — точки, где лидер ещё прежний, поэтому внутри [low, high] (на сетке и в точках бисекции)
лидер гарантированно тот же.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field

import numpy as np

from app.methods.topsis import normalize_weights, topsis

# Оценщик: (матрица, веса, направления, id) → (баллы «больше — лучше», порядок индексов).
Scorer = Callable[[np.ndarray, np.ndarray, Sequence[str], Sequence[Hashable]], tuple[np.ndarray, np.ndarray]]

DEFAULT_STEP = 0.01
REFINE_TOL = 1e-4
CURVE_STEP = 0.05
CURVE_TOP = 3
STABLE_MARGIN = 0.05


def _topsis_scorer(x, w, d, ids):  # type: ignore[no-untyped-def]
    res = topsis(x, w, d, ids)
    return res.closeness, res.order


def _saw_scorer(x, w, d, ids):  # type: ignore[no-untyped-def]
    from app.methods.saw import saw

    res = saw(x, w, d, ids)
    return res.scores, res.order


def _vikor_scorer(x, w, d, ids):  # type: ignore[no-untyped-def]
    from app.methods.vikor import vikor

    res = vikor(x, w, d, ids)
    return res.scores, res.order


SCORERS: dict[str, Scorer] = {"topsis": _topsis_scorer, "saw": _saw_scorer, "vikor": _vikor_scorer}


@dataclass
class CriterionSensitivity:
    index: int
    weight: float
    low: float
    high: float
    leader_below: Hashable | None
    leader_above: Hashable | None
    margin: float
    curve: list[tuple[float, dict[Hashable, float]]] = field(default_factory=list)


@dataclass
class SensitivityResult:
    leader: Hashable
    weights: np.ndarray
    criteria: list[CriterionSensitivity]
    stability: float
    top: list[Hashable]


def reweight(w: np.ndarray, k: int, wk: float) -> np.ndarray:
    """Вес k-го критерия := wk, остальные пропорционально, Σ = 1."""
    out = np.empty_like(w)
    rest = 1.0 - w[k]
    if rest <= 1e-15:  # единственный критерий — остальные веса нулевые
        out[:] = 0.0
    else:
        out[:] = w * (1.0 - wk) / rest
    out[k] = wk
    return out


def sensitivity(
    matrix: Sequence[Sequence[float]] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    directions: Sequence[str],
    ids: Sequence[Hashable],
    scorer: Scorer = _topsis_scorer,
    step: float = DEFAULT_STEP,
    tol: float = REFINE_TOL,
    curve_step: float = CURVE_STEP,
    curve_top: int = CURVE_TOP,
) -> SensitivityResult:
    if not 0 < step <= 0.5:
        raise ValueError("Шаг анализа чувствительности должен быть в диапазоне (0; 0,5]")
    x = np.asarray(matrix, dtype=float)
    w = normalize_weights(weights)
    ids = list(ids)
    n = w.size

    _, order0 = scorer(x, w, directions, ids)
    leader_idx = int(order0[0])
    top = [int(i) for i in order0[:curve_top]]

    def leader(k: int, wk: float) -> int:
        if n == 1:
            return leader_idx  # при одном критерии нормализация весов не меняет ранжирование
        _, order = scorer(x, reweight(w, k, wk), directions, ids)
        return int(order[0])

    def refine(k: int, same: float, diff: float) -> tuple[float, int]:
        while abs(diff - same) > tol:
            mid = (same + diff) / 2
            if leader(k, mid) == leader_idx:
                same = mid
            else:
                diff = mid
        return same, leader(k, diff)

    grid = np.round(np.arange(0.0, 1.0 + step / 2, step), 10)
    if grid[-1] < 1.0:
        grid = np.append(grid, 1.0)
    grid[-1] = 1.0

    criteria: list[CriterionSensitivity] = []
    for k in range(n):
        cur = float(w[k])
        high, above = 1.0, None
        prev = cur
        for p in (float(g) for g in grid if g > cur + 1e-12):
            if leader(k, p) != leader_idx:
                high, above_idx = refine(k, prev, p)
                above = ids[above_idx]
                break
            prev = p
        low, below = 0.0, None
        prev = cur
        for p in (float(g) for g in grid[::-1] if g < cur - 1e-12):
            if leader(k, p) != leader_idx:
                low, below_idx = refine(k, prev, p)
                below = ids[below_idx]
                break
            prev = p
        distances = []
        if below is not None:
            distances.append(cur - low)
        if above is not None:
            distances.append(high - cur)
        # Лидер не меняется ни при каком весе критерия — запас считаем максимальным (1).
        margin = min(distances) if distances else 1.0

        curve = []
        for p in np.round(np.arange(0.0, 1.0 + curve_step / 2, curve_step), 10):
            wk = min(float(p), 1.0)
            sc, _ = scorer(x, reweight(w, k, wk) if n > 1 else w, directions, ids)
            curve.append((wk, {ids[i]: float(sc[i]) for i in top}))
        criteria.append(CriterionSensitivity(k, cur, low, high, below, above, margin, curve))

    stable = sum(1 for c in criteria if c.margin >= STABLE_MARGIN - 1e-12)
    return SensitivityResult(
        leader=ids[leader_idx],
        weights=w,
        criteria=criteria,
        stability=stable / len(criteria),
        top=[ids[i] for i in top],
    )
