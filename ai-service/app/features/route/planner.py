"""Построение маршрута по дням (08-diploma.md §4).

1. Жадная вставка: на каждом шаге для каждого нераспределённого объекта ищется день с наименьшей
   загрузкой, где объект помещается (часы работы, лимит дня, max_per_day), и лучшая позиция в нём
   (минимальный прирост переходов Δ). Вставляется объект с наибольшим отношением
   «полезность / (время посещения + Δ)»; при равенстве — по id.
2. 2-opt внутри каждого дня: разворот участка маршрута принимается, только если суммарное время
   переходов строго уменьшается и все окна часов работы и лимит дня по-прежнему соблюдаются.
3. Повторная вставка оставшихся объектов в освободившееся время, затем снова 2-opt.

Маршрут дня — открытый путь «отель → объекты» (возврат в отель не учитывается). Время — целые минуты,
поэтому расчёт полностью детерминирован.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.features.route.geo import travel_minutes
from app.features.route.opening_hours import OpeningHours, parse_opening_hours
from app.methods.base import sort_key

WEEKDAYS_RU = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
ALGORITHM = "greedy+2opt"


@dataclass(frozen=True)
class RouteItem:
    id: Hashable
    lat: float | None
    lon: float | None
    duration: int
    score: float
    opening_hours: str | None = None


@dataclass(frozen=True)
class Visit:
    id: Hashable
    arrival: int  # фактический приход, минуты от полуночи
    start: int  # начало посещения (≥ arrival — ожидание открытия)
    depart: int
    travel: int


@dataclass
class DayPlan:
    day: int
    date: date
    weekday: int
    visits: list[Visit] = field(default_factory=list)

    @property
    def travel_min(self) -> int:
        return sum(v.travel for v in self.visits)

    @property
    def visit_min(self) -> int:
        return sum(v.depart - v.start for v in self.visits)


@dataclass
class RoutePlan:
    days: list[DayPlan]
    unscheduled: list[tuple[Hashable, str]]
    total_score: float
    day_minutes: int
    travel_before_2opt: int = 0  # суммарные переходы после жадной вставки (для оценки 2-opt)

    @property
    def total_travel(self) -> int:
        return sum(d.travel_min for d in self.days)


class RouteProblem:
    """Подготовленные данные: узел 0 — старт, узлы 1..k — объекты с координатами."""

    def __init__(
        self,
        start: tuple[float, float],
        items: Sequence[RouteItem],
        day_start: int,
        day_minutes: int,
        speed_kmh: float,
    ) -> None:
        self.items = list(items)
        self.hours: list[OpeningHours] = [parse_opening_hours(it.opening_hours) for it in self.items]
        self.t0 = day_start
        self.t_end = day_start + day_minutes
        points = [start] + [(float(it.lat), float(it.lon)) for it in self.items]  # type: ignore[arg-type]
        self.travel = [
            [0 if a == b else travel_minutes(*points[a], *points[b], speed_kmh) for b in range(len(points))]
            for a in range(len(points))
        ]

    def path_travel(self, seq: Sequence[int]) -> int:
        total, pos = 0, 0
        for i in seq:
            total += self.travel[pos][i + 1]
            pos = i + 1
        return total

    def simulate(self, seq: Sequence[int], weekday: int) -> list[Visit] | None:
        """Расписание дня для последовательности объектов или None, если окна/лимит нарушены."""
        t, pos = self.t0, 0
        out: list[Visit] = []
        for i in seq:
            item = self.items[i]
            tr = self.travel[pos][i + 1]
            arrival = t + tr
            start = None
            for a, b in self.hours[i].intervals(weekday):
                s = max(arrival, a)
                if s + item.duration <= b:
                    start = s
                    break
            if start is None:
                return None
            depart = start + item.duration
            if depart > self.t_end:
                return None
            out.append(Visit(item.id, arrival, start, depart, tr))
            t, pos = depart, i + 1
        return out

    def fits_some_window(self, i: int, weekday: int) -> bool:
        """Объект в принципе помещается в этот день (без учёта других объектов и переходов)."""
        dur = self.items[i].duration
        return any(
            min(b, self.t_end) - max(a, self.t0) >= dur for a, b in self.hours[i].intervals(weekday)
        )


def two_opt(p: RouteProblem, seq: list[int], weekday: int) -> list[int]:
    """2-opt для открытого пути; результат не длиннее исходного и допустим по окнам."""
    best = list(seq)
    best_len = p.path_travel(best)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
                cand_len = p.path_travel(cand)
                if cand_len < best_len and p.simulate(cand, weekday) is not None:
                    best, best_len, improved = cand, cand_len, True
                    break
            if improved:
                break
    return best


def _greedy_insert(
    p: RouteProblem, plan: list[list[int]], weekdays: list[int], remaining: list[int], max_per_day: int
) -> bool:
    inserted_any = False
    while remaining:
        loads = []
        for d, seq in enumerate(plan):
            sim = p.simulate(seq, weekdays[d]) or []
            loads.append(sum(v.depart - v.start + v.travel for v in sim))
        day_order = sorted(range(len(plan)), key=lambda d: (loads[d], d))
        best: tuple[tuple, int, int, int] | None = None  # (ключ, объект, день, позиция)
        for i in remaining:
            choice = None
            for d in day_order:
                seq = plan[d]
                if len(seq) >= max_per_day:
                    continue
                base = p.path_travel(seq)
                best_pos: tuple[int, int] | None = None
                for pos in range(len(seq) + 1):
                    cand = [*seq[:pos], i, *seq[pos:]]
                    if p.simulate(cand, weekdays[d]) is None:
                        continue
                    delta = p.path_travel(cand) - base
                    if best_pos is None or delta < best_pos[0]:
                        best_pos = (delta, pos)
                if best_pos is not None:
                    choice = (d, best_pos[1], best_pos[0])
                    break  # день с наименьшей загрузкой, где объект помещается
            if choice is None:
                continue
            d, pos, delta = choice
            item = p.items[i]
            ratio = item.score / (item.duration + delta) if item.duration + delta > 0 else float("inf")
            key = (-round(ratio, 12), sort_key(item.id))
            if best is None or key < best[0]:
                best = (key, i, d, pos)
        if best is None:
            break
        _, i, d, pos = best
        plan[d].insert(pos, i)
        remaining.remove(i)
        inserted_any = True
    return inserted_any


def plan_route(
    start: tuple[float, float],
    items: Sequence[RouteItem],
    days: int,
    day_start: int,
    day_minutes: int,
    date_from: date,
    speed_kmh: float = 12.0,
    max_per_day: int = 5,
) -> RoutePlan:
    if days < 1:
        raise ValueError("Число дней должно быть не меньше 1")
    if day_start < 0 or day_minutes <= 0 or day_start + day_minutes > 24 * 60:
        raise ValueError("Начало и длительность дня должны укладываться в сутки")
    if speed_kmh <= 0:
        raise ValueError("Скорость перемещения должна быть больше 0")
    ids_seen: set[Hashable] = set()
    for it in items:
        if it.id in ids_seen:
            raise ValueError(f"Объект {it.id} указан дважды")
        ids_seen.add(it.id)

    located = [it for it in items if it.lat is not None and it.lon is not None]
    unscheduled: list[tuple[Hashable, str]] = [
        (it.id, "no_coordinates") for it in items if it.lat is None or it.lon is None
    ]
    p = RouteProblem(start, located, day_start, day_minutes, speed_kmh)
    dates = [date_from + timedelta(days=d) for d in range(days)]
    weekdays = [dt.weekday() for dt in dates]

    candidates: list[int] = []
    for i, it in enumerate(p.items):
        if it.duration > day_minutes:
            unscheduled.append((it.id, "no_time"))
        elif not any(p.fits_some_window(i, wd) for wd in weekdays):
            unscheduled.append((it.id, "closed"))
        else:
            candidates.append(i)
    candidates.sort(key=lambda i: sort_key(p.items[i].id))

    plan: list[list[int]] = [[] for _ in range(days)]
    _greedy_insert(p, plan, weekdays, candidates, max_per_day)
    travel_before = sum(p.path_travel(seq) for seq in plan)
    plan = [two_opt(p, seq, weekdays[d]) for d, seq in enumerate(plan)]
    if candidates and _greedy_insert(p, plan, weekdays, candidates, max_per_day):
        plan = [two_opt(p, seq, weekdays[d]) for d, seq in enumerate(plan)]
    unscheduled.extend((p.items[i].id, "no_time") for i in candidates)

    day_plans = []
    total_score = 0.0
    for d, seq in enumerate(plan):
        visits = p.simulate(seq, weekdays[d])
        if visits is None:  # не должно случаться: каждое изменение плана проверено simulate
            raise RuntimeError("Внутренняя ошибка построения маршрута")
        total_score += sum(p.items[i].score for i in seq)
        day_plans.append(DayPlan(day=d + 1, date=dates[d], weekday=weekdays[d], visits=visits))
    order = {it.id: n for n, it in enumerate(items)}
    unscheduled.sort(key=lambda u: order[u[0]])
    return RoutePlan(day_plans, unscheduled, total_score, day_minutes, travel_before)


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_hhmm(value: str) -> int:
    try:
        h, m = value.strip().split(":")
        hours, mins = int(h), int(m)
    except ValueError as exc:
        raise ValueError("Время должно быть в формате ЧЧ:ММ") from exc
    if not (0 <= hours <= 23 and 0 <= mins <= 59):
        raise ValueError("Время должно быть в формате ЧЧ:ММ")
    return hours * 60 + mins


def plan_to_dict(plan: RoutePlan) -> dict:
    days = []
    for d in plan.days:
        days.append(
            {
                "day": d.day,
                "date": d.date.isoformat(),
                "weekday": WEEKDAYS_RU[d.weekday],
                "items": [
                    {
                        "id": v.id,
                        "arrive": hhmm(v.start),
                        "depart": hhmm(v.depart),
                        "travel_min": v.travel,
                        "wait_min": v.start - v.arrival,
                    }
                    for v in d.visits
                ],
                "travel_min": d.travel_min,
                "visit_min": d.visit_min,
                "free_min": plan.day_minutes - d.travel_min - d.visit_min,
            }
        )
    return {
        "days": days,
        "unscheduled": [{"id": i, "reason": r} for i, r in plan.unscheduled],
        "total_score": round(plan.total_score, 4),
        "total_travel_min": plan.total_travel,
        "algorithm": ALGORITHM,
    }
