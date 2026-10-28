"""Общие помощники для сборки ответа методов МПР (округление, порядок, вклады)."""

from __future__ import annotations

from collections.abc import Hashable, Sequence

import numpy as np

from app.methods.base import sort_key
from app.methods.topsis import normalize_weights


def prepare(
    matrix: Sequence[Sequence[float]] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    directions: Sequence[str],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Проверка входа метода: матрица m × n, нормализованные веса (Σ = 1), маска max-критериев."""
    x = np.asarray(matrix, dtype=float)
    if x.ndim != 2 or x.shape[0] == 0:
        raise ValueError("Матрица альтернатив пуста")
    n = x.shape[1]
    if len(directions) != n:
        raise ValueError("Число направлений не совпадает с числом критериев")
    if any(d not in ("min", "max") for d in directions):
        raise ValueError("Направление критерия — только min или max")
    if not np.all(np.isfinite(x)):
        raise ValueError("Значения критериев должны быть конечными числами")
    w = normalize_weights(weights)
    if w.size != n:
        raise ValueError("Число весов не совпадает с числом критериев")
    return x, w, np.array([d == "max" for d in directions])


def r4(value: float) -> float:
    return round(float(value), 4)


def row4(codes: Sequence[str], arr: np.ndarray) -> dict[str, float]:
    return {code: r4(arr[j]) for j, code in enumerate(codes)}


def contrib_row(codes: Sequence[str], arr: np.ndarray, score: float) -> dict[str, float]:
    """Вклады с округлением до 4 знаков так, чтобы их сумма совпала с округлённым score.

    Остаток округления относится на наибольший вклад (как в TOPSIS).
    """
    out = row4(codes, arr)
    diff = round(score - sum(out.values()), 4)
    if diff and out:
        top = max(out, key=lambda k: out[k])
        out[top] = round(out[top] + diff, 4)
    return out


def order_by(values: np.ndarray, ids: Sequence[Hashable], *, descending: bool) -> np.ndarray:
    """Индексы альтернатив по значению (убыв./возр.), при равенстве — по id.

    Значения округляются до 12 знаков, чтобы шум плавающей точки не ломал правило «при равенстве — по id».
    """
    sign = -1.0 if descending else 1.0
    return np.array(
        sorted(range(len(values)), key=lambda i: (sign * round(float(values[i]), 12), sort_key(ids[i]))),
        dtype=int,
    )
