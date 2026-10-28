"""Корректировка весов профиля по оценке подборки (08-diploma.md §6).

Δ_j = η · ((rating − 3) / 2) · (u_j − ū) + 1·[j ∈ liked] − 1·[j ∈ disliked],  η = 2;
новый вес = clip(round(w_j + Δ_j), 0, 5).

ū — среднее u_j по критериям, участвующим в корректировке (вес > 0 или явная отметка) и имеющим
полезность. Критерий без полезности получает только поправку за отметку. Критерии с весом 0 не
меняются, если пользователь их явно не отметил. Округление — половина вверх от нуля (не банковское),
чтобы результат не зависел от чётности.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

ETA = 2.0
MARK_STEP = 1.0
W_MIN, W_MAX = 0, 5


@dataclass(frozen=True)
class WeightChange:
    code: str
    before: float
    after: int
    delta: float
    reason: str


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


def _reason(code: str, rating: int, u: float | None, mean_u: float, liked: set[str], disliked: set[str]) -> str:
    parts: list[str] = []
    if code in liked:
        parts.append("Вы отметили «понравилось»")
    if code in disliked:
        parts.append("Вы отметили «не понравилось»")
    if rating != 3 and u is not None and abs(u - mean_u) > 1e-12:
        level = "высокая" if rating > 3 else "низкая"
        strength = "сильный" if u > mean_u else "слабый"
        parts.append(f"{level} оценка подборки, {strength} критерий города")
    text = "; ".join(parts) or "округление веса до целого значения"
    return text[:1].upper() + text[1:]


def learn_weights(
    weights: Mapping[str, float],
    utilities: Mapping[str, float],
    rating: int,
    liked: Iterable[str] = (),
    disliked: Iterable[str] = (),
    eta: float = ETA,
) -> tuple[dict[str, int], list[WeightChange]]:
    if not 1 <= rating <= 5:
        raise ValueError("Оценка должна быть от 1 до 5")
    liked_set, disliked_set = set(liked), set(disliked)
    both = liked_set & disliked_set
    if both:
        raise ValueError(
            "Критерий не может быть одновременно в «понравилось» и «не понравилось»: " + ", ".join(sorted(both))
        )
    # Отметки критериев, которых нет в весах профиля (например, критерии отеля), не на что применять.
    liked_set &= set(weights)
    disliked_set &= set(weights)
    for code, u in utilities.items():
        if not 0.0 <= float(u) <= 1.0:
            raise ValueError(f"Полезность критерия «{code}» должна быть в диапазоне 0–1")

    marked = liked_set | disliked_set
    active = [c for c in weights if weights[c] > 0 or c in marked]
    known = [float(utilities[c]) for c in active if c in utilities]
    mean_u = sum(known) / len(known) if known else 0.0
    factor = eta * (rating - 3) / 2

    after: dict[str, int] = {}
    changes: list[WeightChange] = []
    for code, w in weights.items():
        if code not in active:
            after[code] = round_half_up(float(w))  # вес 0 без отметки — не трогаем
            continue
        u = float(utilities[code]) if code in utilities else None
        delta = (factor * (u - mean_u) if u is not None else 0.0)
        delta += MARK_STEP * (code in liked_set) - MARK_STEP * (code in disliked_set)
        new = min(W_MAX, max(W_MIN, round_half_up(float(w) + delta)))
        after[code] = new
        if new != w:
            changes.append(
                WeightChange(code, float(w), new, delta, _reason(code, rating, u, mean_u, liked_set, disliked_set))
            )
    return after, changes
