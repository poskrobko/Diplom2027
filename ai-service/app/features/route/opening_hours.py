"""Разбор часов работы в подмножестве формата OpenStreetMap `opening_hours`.

Поддерживается: `24/7`; дни `Mo`…`Su`, диапазоны (`Mo-Fr`, через неделю `Th-Tu`), перечни через
запятую (`Mo-We,Fr-Su`); один или несколько интервалов времени через запятую (`09:00-13:00,14:00-18:00`);
правила через `;` (более позднее правило заменяет более раннее для своих дней); `off`/`closed`;
правило без дней (`10:00-18:00`) — на все дни; дополнительное правило через запятую после времени
(`Mo-Fr 08:00-12:00, Sa 09:00-12:00`); правила праздничных дней (`PH`, `SH`) пропускаются.
Интервал через полночь (`18:00-02:00`) обрезается до 24:00 этого дня.

Дни, не упомянутые ни в одном правиле, — выходные (как в OSM). Нераспознанная строка или пустое
значение — «открыто весь день» (контракт 08-diploma.md §4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DAY_CODES = ("mo", "tu", "we", "th", "fr", "sa", "su")
DAY_MINUTES = 24 * 60
Interval = tuple[int, int]  # минуты от полуночи, [start, end)

_TOKEN_RE = re.compile(
    r"""
    (?P<time>\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\+?)
  | (?P<days>(?:mo|tu|we|th|fr|sa|su)(?:\s*-\s*(?:mo|tu|we|th|fr|sa|su))?)
  | (?P<off>off|closed)
  | (?P<sep>,)
  | (?P<space>\s+)
    """,
    re.VERBOSE | re.IGNORECASE,
)
_HOLIDAY_RE = re.compile(r"^\s*(PH|SH)\b", re.IGNORECASE)


@dataclass(frozen=True)
class OpeningHours:
    """Недельное расписание: для дня 0 (Пн) … 6 (Вс) — список интервалов работы."""

    week: tuple[tuple[Interval, ...], ...]
    recognized: bool = True

    @classmethod
    def always(cls, recognized: bool = True) -> OpeningHours:
        return cls(week=tuple(((0, DAY_MINUTES),) for _ in range(7)), recognized=recognized)

    def intervals(self, weekday: int) -> tuple[Interval, ...]:
        return self.week[weekday % 7]

    def is_open_for(self, weekday: int, duration: int) -> bool:
        """Есть ли в этот день интервал, вмещающий визит длительностью duration минут."""
        return any(end - start >= duration for start, end in self.intervals(weekday))


class _Unrecognized(ValueError):
    pass


def _minutes(hhmm: str) -> int:
    h, m = hhmm.strip().split(":")
    hours, mins = int(h), int(m)
    if mins > 59 or hours > 24 or (hours == 24 and mins):
        raise _Unrecognized(hhmm)
    return hours * 60 + mins


def _time_interval(token: str) -> Interval:
    start_s, end_s = token.rstrip("+").split("-")
    start, end = _minutes(start_s), _minutes(end_s)
    if token.endswith("+"):
        end = DAY_MINUTES  # «и далее» — до конца дня
    if end <= start:
        end = DAY_MINUTES  # через полночь — до 24:00 этого дня
    if start >= DAY_MINUTES:
        raise _Unrecognized(token)
    return start, end


def _day_range(token: str) -> list[int]:
    parts = [p.strip().lower() for p in token.split("-")]
    a = DAY_CODES.index(parts[0])
    if len(parts) == 1:
        return [a]
    b = DAY_CODES.index(parts[1])
    return [(a + i) % 7 for i in range(((b - a) % 7) + 1)]


def _merge(intervals: list[Interval]) -> tuple[Interval, ...]:
    out: list[list[int]] = []
    for start, end in sorted(intervals):
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return tuple((s, e) for s, e in out)


def _parse_rule(rule: str) -> list[tuple[list[int], list[Interval] | None]]:
    """Правило → список (дни, интервалы | None для off). Несколько групп — при «, Sa …»."""
    groups: list[tuple[list[int], list[Interval] | None]] = []
    days: list[int] = []
    times: list[Interval] = []
    off = False
    pos = 0
    state = "days"  # days → times
    while pos < len(rule):
        m = _TOKEN_RE.match(rule, pos)
        if not m:
            raise _Unrecognized(rule)
        pos = m.end()
        kind = m.lastgroup
        if kind in ("space", "sep"):
            continue
        if kind == "days":
            if state == "times":  # началась новая группа после времени: «Mo-Fr 08:00-12:00, Sa …»
                groups.append((days or list(range(7)), None if off else times))
                days, times, off, state = [], [], False, "days"
            days.extend(_day_range(m.group("days")))
        elif kind == "time":
            if off:
                raise _Unrecognized(rule)
            times.append(_time_interval(m.group("time")))
            state = "times"
        elif kind == "off":
            if times:
                raise _Unrecognized(rule)
            off, state = True, "times"
    if state != "times":
        if not days:
            raise _Unrecognized(rule)
        times = [(0, DAY_MINUTES)]  # «Mo-Fr» без времени — весь день
    groups.append((days or list(range(7)), None if off else times))
    return groups


def parse_opening_hours(value: str | None) -> OpeningHours:
    if value is None:
        return OpeningHours.always(recognized=False)
    text = value.strip().replace("–", "-").replace("—", "-")
    if not text:
        return OpeningHours.always(recognized=False)
    if text.lower() == "24/7":
        return OpeningHours.always()
    week: list[list[Interval]] = [[] for _ in range(7)]
    try:
        rules = [r.strip() for r in text.split(";") if r.strip()]
        if not rules:
            raise _Unrecognized(text)
        for rule in rules:
            if _HOLIDAY_RE.match(rule):
                continue  # праздничные дни не моделируются
            for days, intervals in _parse_rule(rule):
                for d in dict.fromkeys(days):
                    week[d] = [] if intervals is None else list(intervals)
    except (_Unrecognized, ValueError, IndexError):
        return OpeningHours.always(recognized=False)
    return OpeningHours(week=tuple(_merge(day) for day in week))
