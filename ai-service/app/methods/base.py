"""Общая постановка задачи многокритериального ранжирования для всех методов МПР."""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RankProblem:
    """Матрица «альтернативы × критерии» только по критериям с весом > 0."""

    codes: list[str]
    weights: list[float]  # исходные (ненормализованные) веса
    directions: list[str]
    ids: list[Hashable]
    matrix: np.ndarray


def sort_key(alt_id: Hashable) -> tuple[int, int | str]:
    """Ключ для упорядочивания id: сначала числа по значению, затем строки."""
    if isinstance(alt_id, bool):
        return (1, str(alt_id))
    if isinstance(alt_id, int):
        return (0, alt_id)
    return (1, str(alt_id))


def build_problem(
    criteria: Iterable[tuple[str, float, str]],
    alternatives: Iterable[tuple[Hashable, Mapping[str, float | None]]],
) -> RankProblem:
    """Собирает задачу; ошибки входных данных — ValueError с текстом на русском."""
    codes: list[str] = []
    weights: list[float] = []
    directions: list[str] = []
    seen: set[str] = set()
    for code, weight, direction in criteria:
        if code in seen:
            raise ValueError(f"Критерий «{code}» указан дважды")
        seen.add(code)
        if weight < 0 or not math.isfinite(weight):
            raise ValueError(f"Вес критерия «{code}» должен быть неотрицательным числом")
        if weight == 0:
            continue  # нулевой вес — критерий не участвует в расчёте
        codes.append(code)
        weights.append(float(weight))
        directions.append(direction)
    if not codes:
        raise ValueError("Хотя бы один критерий должен иметь вес больше 0")

    ids: list[Hashable] = []
    rows: list[list[float]] = []
    seen_ids: set[Hashable] = set()
    for alt_id, values in alternatives:
        if alt_id in seen_ids:
            raise ValueError(f"Альтернатива {alt_id} указана дважды")
        seen_ids.add(alt_id)
        missing = [c for c in codes if values.get(c) is None]
        if missing:
            raise ValueError(
                f"У альтернативы {alt_id} нет значений критериев: {', '.join(missing)}"
            )
        row = [float(values[c]) for c in codes]  # type: ignore[arg-type]
        if not all(math.isfinite(v) for v in row):
            raise ValueError(f"У альтернативы {alt_id} есть нечисловые значения критериев")
        ids.append(alt_id)
        rows.append(row)
    if not ids:
        raise ValueError("Нужна хотя бы одна альтернатива")
    return RankProblem(codes, weights, directions, ids, np.asarray(rows, dtype=float))
