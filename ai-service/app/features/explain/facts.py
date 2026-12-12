"""Факты для промпта и шаблонное (резервное) обоснование — только из входных данных."""

from __future__ import annotations

from app.features.explain.schemas import ExplainCity, ExplainFactor, ExplainRequest

MONTHS_PREP = (
    "январе", "феврале", "марте", "апреле", "мае", "июне",
    "июле", "августе", "сентябре", "октябре", "ноябре", "декабре",
)
CLIMATES = {"hot": "жаркий", "warm": "тёплый", "mild": "умеренный", "cool": "прохладный"}
METHOD_NAMES = {"topsis": "TOPSIS", "saw": "SAW", "vikor": "VIKOR", "consensus": "сводный рейтинг (метод Борда)"}
PLACES = ("первом", "втором", "третьем", "четвёртом", "пятом")


def num(x: float) -> str:
    """Число в русской записи: 0.61 → «0,61», 7.0 → «7»."""
    if float(x).is_integer():
        return str(int(x))
    return f"{round(float(x), 4):g}".replace(".", ",")


def method_name(req: ExplainRequest) -> str:
    return req.method_name or METHOD_NAMES.get(req.method, req.method)


BYN_SIGN = "\ue000"


def _factor(f: ExplainFactor) -> str:
    if f.display:
        # Символ знака рубля модели неизвестен (его рисует шрифт клиента), в фактах — словами.
        return f"{f.name} ({f.display.replace(BYN_SIGN, 'руб.')})"
    if f.value is not None:
        return f"{f.name} ({num(f.value)})"
    return f.name


def _city_title(c: ExplainCity) -> str:
    return f"{c.name} ({c.country})" if c.country else c.name


def facts_text(req: ExplainRequest) -> str:
    p = req.profile
    lines = [f"Метод ранжирования: {method_name(req)}."]
    prof = []
    if p.month:
        prof.append(f"поездка в {MONTHS_PREP[p.month - 1]}")
    if p.nights:
        prof.append(f"ночей — {p.nights}")
    if p.adults is not None:
        prof.append(f"взрослых — {p.adults}")
    if p.children:
        prof.append(f"детей — {p.children}")
    if p.budget_byn:
        prof.append(f"бюджет — до {num(p.budget_byn)} белорусских рублей")
    if p.visa_free_only:
        prof.append("только страны без визы")
    if p.max_flight_hours:
        prof.append(f"перелёт не дольше {num(p.max_flight_hours)} ч")
    if p.preferred_climate:
        prof.append(f"желаемый климат — {CLIMATES.get(p.preferred_climate, p.preferred_climate)}")
    prof.extend(p.constraints)
    if prof:
        lines.append("Профиль туриста: " + "; ".join(prof) + ".")
    if p.important:
        lines.append("Самое важное для туриста: " + ", ".join(i.name for i in p.important) + ".")
    if p.interests_text:
        lines.append(f"Интересы туриста: {p.interests_text}.")
    lines.append("Лучшие направления по рейтингу:")
    for c in sorted(req.cities, key=lambda c: c.rank):
        line = f"{c.rank}. {_city_title(c)} — балл {num(c.score)}."
        if c.strengths:
            line += " Сильные стороны: " + ", ".join(_factor(f) for f in c.strengths) + "."
        if c.weaknesses:
            line += " Слабые стороны: " + ", ".join(_factor(f) for f in c.weaknesses) + "."
        lines.append(line)
    if req.excluded:
        parts = []
        for e in req.excluded:
            part = f"{e.reason} — {e.count}"
            if e.cities:
                part += " (" + ", ".join(e.cities) + ")"
            parts.append(part)
        lines.append("Исключены по ограничениям профиля: " + "; ".join(parts) + ".")
    return "\n".join(lines)


def _names(factors: list[ExplainFactor]) -> str:
    names = [f.name[:1].lower() + f.name[1:] for f in factors]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " и " + names[-1]


def template_text(req: ExplainRequest) -> str:
    """Шаблонное обоснование: используется, если LLM недоступна или её ответ не прошёл проверку."""
    cities = sorted(req.cities, key=lambda c: c.rank)
    leader = cities[0]
    sentences = []
    first = f"Лучше всего вашему профилю соответствует {_city_title(leader)}"
    if leader.strengths:
        first += f": сильные стороны направления — {_names(leader.strengths)}"
    sentences.append(first + ".")
    if leader.weaknesses:
        sentences.append(f"Слабее у этого направления {_names(leader.weaknesses)}.")
    for place, c in enumerate(cities[1:], start=1):
        s = f"На {PLACES[place]} месте — {_city_title(c)}"
        if c.strengths:
            s += f", выделяется по критериям: {_names(c.strengths)}"
        sentences.append(s + ".")
    rating = f"Рейтинг построен методом {method_name(req)}"
    if req.profile.important:
        imp = [i.name[:1].lower() + i.name[1:] for i in req.profile.important]
        rating += " с учётом того, что для вас важнее всего: " + ", ".join(imp)
    sentences.append(rating + ".")
    if req.excluded:
        reasons = [f"{e.reason[:1].lower() + e.reason[1:]} — {e.count}" for e in req.excluded if e.count]
        if reasons:
            sentences.append("Часть направлений исключена по ограничениям профиля: " + "; ".join(reasons) + ".")
    return " ".join(sentences)
