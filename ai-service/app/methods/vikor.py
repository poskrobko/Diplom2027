"""Метод VIKOR — компромиссное ранжирование (08-diploma.md §1). Чистые функции NumPy."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

from app.methods.base import RankProblem
from app.methods.output import contrib_row, order_by, prepare, r4, row4
from app.methods.registry import register

DEFAULT_V = 0.5  # вес стратегии «большинства» (S) против «вето» (R)


@dataclass(frozen=True)
class VikorResult:
    weights: np.ndarray  # нормализованные веса, Σ = 1
    best: np.ndarray  # f_j*
    worst: np.ndarray  # f_j−
    regret: np.ndarray  # d_ij = w_j (f_j* − x_ij)/(f_j* − f_j−), m × n
    s: np.ndarray  # S_i — групповая полезность (сумма сожалений)
    r: np.ndarray  # R_i — индивидуальное сожаление (максимум)
    q: np.ndarray  # Q_i — компромиссный индекс, меньше — лучше
    scores: np.ndarray  # 1 − Q_i
    utility: np.ndarray  # 1 − d_ij / w_j ∈ [0, 1] (доля пути от худшего значения к лучшему)
    contributions: np.ndarray  # Σ по строке = score_i
    order: np.ndarray  # индексы по возрастанию Q, при равенстве — по id
    dq: float
    c1: bool  # приемлемое преимущество
    c2: bool  # приемлемая стабильность
    compromise: list[int]  # индексы компромиссного множества


def vikor(
    matrix: Sequence[Sequence[float]] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    directions: Sequence[str],
    ids: Sequence[Hashable] | None = None,
    v: float = DEFAULT_V,
) -> VikorResult:
    if not 0.0 <= v <= 1.0:
        raise ValueError("Параметр v метода VIKOR должен быть в диапазоне 0–1")
    x, w, is_max = prepare(matrix, weights, directions)
    m = x.shape[0]
    keys = list(ids) if ids is not None else list(range(m))
    if len(keys) != m:
        raise ValueError("Число идентификаторов не совпадает с числом альтернатив")

    best = np.where(is_max, x.max(axis=0), x.min(axis=0))
    worst = np.where(is_max, x.min(axis=0), x.max(axis=0))
    span = best - worst  # для min-критерия отрицателен — знак сокращается с (f* − x)
    frac = np.divide(best - x, span, out=np.zeros_like(x), where=span != 0)  # 0 при равенстве границ
    d = w * frac
    s = d.sum(axis=1)
    r = d.max(axis=1)

    def scaled(values: np.ndarray) -> np.ndarray:
        lo, hi = values.min(), values.max()
        if hi - lo <= 1e-15:
            return np.zeros_like(values)  # слагаемое 0 при нулевом знаменателе
        return (values - lo) / (hi - lo)

    q = v * scaled(s) + (1 - v) * scaled(r)
    scores = 1.0 - q
    order = order_by(q, keys, descending=False)

    utility = np.divide(w - d, w, out=np.ones_like(d), where=w > 0)
    gain = w - d  # w_j − d_ij ≥ 0
    total = gain.sum(axis=1, keepdims=True)
    share = np.divide(gain, total, out=np.broadcast_to(w, d.shape).copy(), where=total > 0)
    contributions = scores[:, None] * share

    # Условия компромисса.
    a1 = int(order[0])
    if m >= 2:
        dq = 1.0 / (m - 1)
        a2 = int(order[1])
        c1 = bool(q[a2] - q[a1] >= dq - 1e-12)
    else:
        dq, a2, c1 = 0.0, a1, True
    tol = 1e-12
    c2 = bool(s[a1] <= s.min() + tol or r[a1] <= r.min() + tol)
    if not c1:
        compromise = [int(i) for i in order if q[i] - q[a1] < dq - 1e-12]
    elif not c2:
        compromise = [a1, a2]
    else:
        compromise = [a1]

    return VikorResult(
        weights=w,
        best=best,
        worst=worst,
        regret=d,
        s=s,
        r=r,
        q=q,
        scores=scores,
        utility=utility,
        contributions=contributions,
        order=order,
        dq=dq,
        c1=c1,
        c2=c2,
        compromise=compromise,
    )


@register(
    "vikor",
    name="VIKOR",
    description=(
        "Компромиссное ранжирование: учитывает и суммарное отклонение от лучших значений, и самое "
        "большое отклонение по отдельному критерию; проверяет условия приемлемого компромисса."
    ),
    flag="vikor",
)
def rank_vikor(problem: RankProblem) -> dict:
    res = vikor(problem.matrix, problem.weights, problem.directions, problem.ids)
    codes, ids = problem.codes, problem.ids
    ranking = []
    for rank, i in enumerate(res.order, start=1):
        score = r4(res.scores[i])
        ranking.append(
            {
                "id": ids[i],
                "rank": rank,
                "score": score,
                "normalized": row4(codes, res.utility[i]),
                "weighted": row4(codes, res.weights - res.regret[i]),
                "contributions": contrib_row(codes, res.contributions[i], score),
                "S": r4(res.s[i]),
                "R": r4(res.r[i]),
                "Q": r4(res.q[i]),
            }
        )
    return {
        "method": "vikor",
        "weights": row4(codes, res.weights),
        "ranking": ranking,
        "vikor": {
            "v": DEFAULT_V,
            "S": {str(ids[i]): r4(res.s[i]) for i in res.order},
            "R": {str(ids[i]): r4(res.r[i]) for i in res.order},
            "Q": {str(ids[i]): r4(res.q[i]) for i in res.order},
            "dq": r4(res.dq),
            "c1": res.c1,
            "c2": res.c2,
            "compromise_set": [ids[i] for i in res.compromise],
        },
    }
