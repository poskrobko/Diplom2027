"""Сводный рейтинг по нескольким методам: метод Борда и коэффициент конкордации Кендалла W."""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from app.methods.base import sort_key

TIE_BREAK_METHOD = "topsis"


@dataclass(frozen=True)
class ConsensusRow:
    id: Hashable
    rank: int
    borda: int
    ranks: dict[str, int]


def borda(
    ranks: Mapping[str, Mapping[Hashable, int]],
    ids: Sequence[Hashable],
    tie_break: str = TIE_BREAK_METHOD,
) -> list[ConsensusRow]:
    """Очки Борда: по каждому методу альтернатива получает m − rank (m — число альтернатив).

    Порядок — по убыванию суммы очков; при равенстве — лучший ранг метода `tie_break`
    (если его нет среди методов — первого метода), затем id.
    """
    if not ranks:
        raise ValueError("Нужен хотя бы один метод")
    m = len(ids)
    methods = list(ranks)
    for code in methods:
        if set(ranks[code]) != set(ids):
            raise ValueError(f"Ранги метода «{code}» заданы не для всех альтернатив")
    tb = tie_break if tie_break in ranks else methods[0]
    totals = {a: sum(m - int(ranks[c][a]) for c in methods) for a in ids}
    ordered = sorted(ids, key=lambda a: (-totals[a], int(ranks[tb][a]), sort_key(a)))
    return [
        ConsensusRow(id=a, rank=pos, borda=totals[a], ranks={c: int(ranks[c][a]) for c in methods})
        for pos, a in enumerate(ordered, start=1)
    ]


def kendall_w(rank_matrix: Sequence[Sequence[float]] | np.ndarray) -> float:
    """Коэффициент конкордации Кендалла для матрицы рангов k × n (k методов, n альтернатив).

    W = 12 S / (k² (n³ − n)), S = Σ_i (R_i − k(n + 1)/2)², R_i — сумма рангов альтернативы.
    Ранги без связей (методы ранжируют строго). Вырожденные случаи (n = 1 или k = 1) — W = 1.
    """
    r = np.asarray(rank_matrix, dtype=float)
    if r.ndim != 2 or r.size == 0:
        raise ValueError("Матрица рангов пуста")
    k, n = r.shape
    if n < 2 or k < 2:
        return 1.0
    totals = r.sum(axis=0)
    s = float(((totals - k * (n + 1) / 2) ** 2).sum())
    w = 12.0 * s / (k**2 * (n**3 - n))
    return float(min(1.0, max(0.0, w)))
