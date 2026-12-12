"""Форматирование чисел и дат для текстов на русском языке."""

from app.services.criteria_values import round_half_up, round_int

MONTHS_NOMINATIVE = (
    "январь",
    "февраль",
    "март",
    "апрель",
    "май",
    "июнь",
    "июль",
    "август",
    "сентябрь",
    "октябрь",
    "ноябрь",
    "декабрь",
)
MONTHS_PREPOSITIONAL = (
    "январе",
    "феврале",
    "марте",
    "апреле",
    "мае",
    "июне",
    "июле",
    "августе",
    "сентябре",
    "октябре",
    "ноябре",
    "декабре",
)


def plural(n: int, one: str, few: str, many: str) -> str:
    """Склонение существительного после числа: 1 ночь, 2 ночи, 5 ночей."""
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def fmt_number(value: float, digits: int = 1) -> str:
    """Число с десятичной запятой без лишних нулей: 4.0 → «4», 3.25 → «3,3»."""
    rounded = round_half_up(float(value), digits)
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.{digits}f}".rstrip("0").replace(".", ",")


# Знак белорусского рубля ещё не включён в Unicode: символ личной области, его рисует шрифт клиента (byn-sign).
BYN_SIGN = "\ue000"


def fmt_money(value: float) -> str:
    """Сумма в белорусских рублях с разделением разрядов и знаком рубля после числа: 1850 → «1 850 ⟨знак⟩»."""
    return f"{round_int(float(value)):,}".replace(",", " ") + " " + BYN_SIGN


def fmt_score(value: float) -> str:
    return f"{float(value):.2f}".replace(".", ",")


def short_text(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",.;:—- ")
    return cut + "…"


def capitalize_first(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text
