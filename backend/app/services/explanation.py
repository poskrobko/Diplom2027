"""Шаблонное обоснование результатов на русском языке (в курсовой флаг ai_explanation выключен)."""

from collections import Counter
from dataclasses import dataclass

from app.services.formatting import fmt_money, fmt_number, fmt_score, lower_first, plural


@dataclass
class RankedCity:
    name: str
    country: str
    score: float
    strengths: list[str]
    weaknesses: list[str]
    trip_cost: float | None


def _join(names: list[str]) -> str:
    return ", ".join(lower_first(n) for n in names)


def level1_explanation(
    results: list[RankedCity], excluded_reasons: list[str], method_name: str, total_cities: int
) -> str:
    """Обоснование подбора направлений: лидер, его сильные/слабые стороны, альтернативы, исключения."""
    parts: list[str] = []
    if not results:
        parts.append("Ни один город не удовлетворяет заданным ограничениям.")
        if excluded_reasons:
            top = Counter(excluded_reasons).most_common(3)
            reasons = "; ".join(f"{lower_first(text)} — {n}" for text, n in top)
            parts.append(f"Основные причины исключения: {reasons}.")
        parts.append(
            "Попробуйте ослабить ограничения: увеличить бюджет, допустимое время перелёта или разрешить страны с визой."
        )
        return " ".join(parts)

    best = results[0]
    if len(results) == 1:
        parts.append(
            f"Заданным ограничениям соответствует только один город — {best.name} ({best.country}), "
            "поэтому сравнение не требуется."
        )
    else:
        parts.append(
            f"Лучше всего вашим предпочтениям соответствует {best.name} ({best.country}): "
            f"итоговая оценка {fmt_score(best.score)} по методу {method_name}."
        )
        if best.strengths:
            parts.append(f"Сильные стороны: {_join(best.strengths)}.")
        if best.weaknesses:
            parts.append(f"Слабее других: {_join(best.weaknesses)}.")
    if best.trip_cost is not None:
        parts.append(f"Оценочная стоимость поездки — {fmt_money(best.trip_cost)}.")
    if len(results) > 1:
        others = ", ".join(f"{r.name} ({fmt_score(r.score)})" for r in results[1:3])
        parts.append(f"Следующие варианты: {others}.")
    if excluded_reasons:
        n = len(excluded_reasons)
        parts.append(
            f"Из {total_cities} {plural(total_cities, 'города', 'городов', 'городов')} "
            f"{plural(n, 'исключён', 'исключены', 'исключены')} {n} "
            "по вашим ограничениям."
        )
    return " ".join(parts)


def selection_explanation(
    city: str,
    country: str,
    city_rank: int | None,
    candidates: int | None,
    city_score: float | None,
    method_name: str,
    strengths: list[str],
    hotel: str | None,
    hotel_stars: int | None,
    hotel_rating: float | None,
    hotel_rank: int | None,
    hotels_total: int,
    attractions: list[str],
    total_cost: int,
    cost_parts: dict[str, int],
) -> str:
    """Обоснование сохранённой подборки."""
    parts: list[str] = []
    if city_rank is not None and candidates and candidates > 1 and city_score is not None:
        parts.append(
            f"{city} ({country}) — {city_rank}-е место из {candidates} по методу {method_name} "
            f"(оценка {fmt_score(city_score)})."
        )
    else:
        parts.append(f"{city} ({country}) — направление, подходящее под ваши ограничения.")
    if strengths:
        parts.append(f"Сильные стороны направления: {_join(strengths)}.")
    if hotel:
        details = ", ".join(
            x
            for x in (
                f"{hotel_stars}★" if hotel_stars else "",
                f"рейтинг гостей {fmt_number(hotel_rating)}" if hotel_rating is not None else "",
            )
            if x
        )
        if hotel_rank == 1 and hotels_total > 1:
            place = f"лучший вариант по вашим предпочтениям среди {hotels_total}"
        elif hotel_rank is not None and hotels_total > 1:
            place = f"{hotel_rank}-е место из {hotels_total} по вашим предпочтениям"
        else:
            place = "выбран вами"
        parts.append(f"Отель «{hotel}» ({details}) — {place}.")
    if attractions:
        parts.append(f"Достопримечательности, подобранные по вашим интересам: {', '.join(attractions)}.")
    parts.append(
        f"Оценочная стоимость поездки — {fmt_money(total_cost)} (перелёт {fmt_money(cost_parts['flight'])}, "
        f"проживание {fmt_money(cost_parts['lodging'])}, ежедневные расходы {fmt_money(cost_parts['daily'])})."
    )
    return " ".join(parts)
