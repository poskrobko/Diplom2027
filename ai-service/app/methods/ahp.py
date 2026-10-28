"""Метод анализа иерархий (МАИ, Саати): веса по матрицам попарных сравнений (08-diploma.md §2).

Чистые функции NumPy: сборка обратносимметричной матрицы из верхнего треугольника, главный
собственный вектор степенным методом, λmax, CI, CR, подсказка по несогласованной паре,
глобальные веса двухуровневой иерархии «группы → критерии».
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

# Случайный индекс согласованности Саати RI(n).
RANDOM_INDEX: dict[int, float] = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}
CR_THRESHOLD = 0.10
SAATY_SCALE: tuple[float, ...] = tuple([1 / k for k in range(9, 1, -1)] + [float(k) for k in range(1, 10)])
MIN_VALUE, MAX_VALUE = 1 / 9, 9.0
ROOT_CODE = "groups"  # код матрицы верхнего уровня иерархии

_VALUE_TOL = 1e-3  # допуск для значений вида 0.11111 (1/9 с округлением)


@dataclass(frozen=True)
class Suggestion:
    row: int
    col: int
    current: float
    recommended: float


@dataclass(frozen=True)
class AhpResult:
    matrix: np.ndarray
    weights: np.ndarray  # главный собственный вектор, Σ = 1
    lambda_max: float
    ci: float
    cr: float
    consistent: bool
    iterations: int
    suggestion: Suggestion | None


def matrix_from_upper(upper: Sequence[Sequence[float]], n: int) -> np.ndarray:
    """Полная матрица n × n по верхнему треугольнику: строка i содержит a_i,i+1 … a_i,n.

    Допускается n − 1 строк или n строк с пустой последней; a_ji = 1 / a_ij, диагональ — 1.
    """
    rows = [list(r) for r in upper]
    if len(rows) == n and n > 0 and not rows[-1]:
        rows = rows[:-1]
    if len(rows) != max(n - 1, 0):
        raise ValueError(f"Для {n} элементов нужно {max(n - 1, 0)} строк верхнего треугольника")
    a = np.ones((n, n), dtype=float)
    for i, row in enumerate(rows):
        if len(row) != n - 1 - i:
            raise ValueError(f"Строка {i + 1} верхнего треугольника должна содержать {n - 1 - i} значений")
        for k, value in enumerate(row):
            j = i + 1 + k
            v = float(value)
            if not math.isfinite(v) or v < MIN_VALUE * (1 - _VALUE_TOL) or v > MAX_VALUE * (1 + _VALUE_TOL):
                raise ValueError("Значения попарных сравнений должны быть в диапазоне от 1/9 до 9")
            a[i, j] = v
            a[j, i] = 1.0 / v
    return a


def principal_eigenvector(a: np.ndarray, tol: float = 1e-9, max_iter: int = 1000) -> tuple[np.ndarray, float, int]:
    """Степенной метод: w_{k+1} = A w_k / Σ(A w_k) до max|Δw| < tol (не более max_iter итераций).

    Для положительной матрицы сходимость к вектору Перрона гарантирована. λmax = Σ_i (A w)_i при Σ w = 1.
    """
    n = a.shape[0]
    w = np.full(n, 1.0 / n)
    iterations = 0
    for iterations in range(1, max_iter + 1):  # noqa: B007 — число итераций нужно после цикла
        aw = a @ w
        new = aw / aw.sum()
        delta = float(np.abs(new - w).max())
        w = new
        if delta < tol:
            break
    lambda_max = float((a @ w).sum())
    return w, lambda_max, iterations


def consistency(lambda_max: float, n: int) -> tuple[float, float]:
    """CI = (λmax − n)/(n − 1), CR = CI / RI(n); для n ≤ 2 — CI = CR = 0."""
    if n <= 2:
        return 0.0, 0.0
    ci = max(0.0, (lambda_max - n) / (n - 1))
    ri = RANDOM_INDEX.get(n, RANDOM_INDEX[9])
    return ci, ci / ri


def nearest_saaty(value: float) -> float:
    """Ближайшее значение шкалы Саати в логарифмической шкале."""
    lv = math.log(value)
    return min(SAATY_SCALE, key=lambda s: (abs(math.log(s) - lv), s))


def worst_pair(a: np.ndarray, w: np.ndarray) -> Suggestion | None:
    """Пара (i < j) с максимальным |ln a_ij − ln(w_i/w_j)| и рекомендуемое значение шкалы Саати."""
    n = a.shape[0]
    best: tuple[float, int, int] | None = None
    for i in range(n):
        for j in range(i + 1, n):
            dev = abs(math.log(a[i, j]) - math.log(w[i] / w[j]))
            if best is None or dev > best[0] + 1e-12:
                best = (dev, i, j)
    if best is None:
        return None
    _, i, j = best
    # Рекомендуемое значение — отношение весов, согласованное с ОСТАЛЬНЫМИ суждениями: веса считаются
    # по матрице без этой пары (метод Харкера для неполных матриц: a_ij = a_ji = 0, на диагонали
    # строк i и j — 2). По исходному w «испорченная» пара тянет веса к себе, и совет был бы слабым.
    b = a.copy()
    b[i, j] = b[j, i] = 0.0
    b[i, i] = b[j, j] = 2.0
    w_other, _, _ = principal_eigenvector(b)
    return Suggestion(
        row=i, col=j, current=float(a[i, j]), recommended=nearest_saaty(float(w_other[i] / w_other[j]))
    )


def ahp(upper: Sequence[Sequence[float]], n: int, threshold: float = CR_THRESHOLD) -> AhpResult:
    if n < 1:
        raise ValueError("Матрица сравнений должна содержать хотя бы один элемент")
    if n > 9:
        raise ValueError("В одной матрице МАИ — не более 9 элементов")
    a = matrix_from_upper(upper, n)
    w, lambda_max, iterations = principal_eigenvector(a)
    ci, cr = consistency(lambda_max, n)
    consistent = cr <= threshold + 1e-12
    return AhpResult(
        matrix=a,
        weights=w,
        lambda_max=lambda_max,
        ci=ci,
        cr=cr,
        consistent=consistent,
        iterations=iterations,
        suggestion=None if consistent else worst_pair(a, w),
    )


def global_weights(
    group_weights: Mapping[str, float],
    local_weights: Mapping[str, Mapping[str, float]],
    hierarchy: Mapping[str, Sequence[str]],
) -> dict[str, float]:
    """Глобальный вес критерия = вес группы × локальный вес внутри группы.

    Группа из одного критерия может не иметь матрицы — её локальный вес 1.
    """
    out: dict[str, float] = {}
    for group, items in hierarchy.items():
        if group not in group_weights:
            raise ValueError(f"Группа «{group}» отсутствует в матрице групп")
        local = local_weights.get(group)
        if local is None:
            if len(items) != 1:
                raise ValueError(f"Нет матрицы сравнений для группы «{group}»")
            local = {items[0]: 1.0}
        for code in items:
            if code not in local:
                raise ValueError(f"Критерий «{code}» отсутствует в матрице группы «{group}»")
            if code in out:
                raise ValueError(f"Критерий «{code}» входит в несколько групп")
            out[code] = float(group_weights[group]) * float(local[code])
    return out
