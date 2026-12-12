"""Резервный разбор русского текста регулярными выражениями."""

from __future__ import annotations

from datetime import date

import pytest

from app.fallback.keyword_parser import parse_text
from app.fallback.keyword_similarity import keyword_similarity
from app.fallback.stemmer import stem, stems

TODAY = date(2026, 10, 27)

# (текст, ожидаемые поля сырого профиля; "weights" — подмножество city_weights,
#  "categories" — обязательные категории)
CASES: list[tuple[str, dict]] = [
    (
        "Хочу в мае на море с ребёнком, до 2000 рублей, без визы",
        {"month": 5, "children": 1, "budget_byn": 2000, "visa_free_only": True,
         "weights": {"beach": 5, "family_friendly": 5}, "categories": ["beach", "family"]},
    ),
    ("Поедем в январе", {"month": 1}),
    ("Отпуск в начале февраля", {"month": 2}),
    ("хотим отдохнуть до мая", {"month": 5}),
    ("в июне или июле", {"month": 6}),
    ("Путешествие с детьми, бюджетно", {"children": 2, "weights": {"trip_cost": 5, "family_friendly": 5}}),
    ("Летим с двумя детьми на две недели", {"children": 2, "nights": 14}),
    ("Вдвоём с женой на неделю в сентябре, музеи и история",
     {"adults": 2, "nights": 7, "month": 9, "categories": ["museum", "history"], "weights": {"culture": 5}}),
    ("Втроём на 10 дней, тусовки и ночная жизнь", {"adults": 3, "nights": 10, "categories": ["nightlife"]}),
    ("На 5 ночей в декабре, хочется жары", {"nights": 5, "month": 12, "preferred_climate": "hot"}),
    ("Куда-нибудь, где прохладно, природа и горы",
     {"preferred_climate": "cool", "categories": ["nature"], "weights": {"nature": 5}}),
    ("Тепло, пляж, до $1500", {"preferred_climate": "warm", "budget_byn": 4470, "categories": ["beach"]}),
    ("Бюджет 1200 usd, недорого", {"budget_byn": 3576, "weights": {"trip_cost": 5}}),
    ("до 3 тысяч долларов на всех", {"budget_byn": 8940}),
    ("до 3 тысяч рублей на всех", {"budget_byn": 3000}),
    ("бюджет 7500 Br", {"budget_byn": 7500}),
    (f"бюджет 7500 {chr(0xE000)}", {"budget_byn": 7500}),
    ("три тысячи byn", {"budget_byn": 3000}),
    ("полторы тысячи долларов максимум", {"budget_byn": 4470}),
    ("до 1000 евро", {"budget_byn": 3360}),
    ("Без тусовок, спокойный отдых", {"weights": {"nightlife": 0, "safety": 5}}),
    ("Не жарко, вкусная еда и вино", {"preferred_climate": "mild", "categories": ["food"]}),
    ("Отель не ниже 4 звёзд с бассейном и завтраком",
     {"min_stars": 4, "amenities": ["pool", "breakfast"]}),
    ("Перелёт не больше 4 часов, безвиз", {"max_flight_hours": 4.0, "visa_free_only": True}),
    ("Хотим летом, на выходные", {"month": 7, "nights": 2}),
    ("Вдвоём с сыном в октябре", {"adults": 1, "children": 1, "month": 10}),
    ("Есть шенген, хочу в Европу на 7 ночей", {"visa_free_only": False, "nights": 7}),
    ("Еду одна, люблю картины и галереи", {"adults": 1, "categories": ["museum"]}),
]


@pytest.mark.parametrize(("text", "expected"), CASES, ids=[c[0][:40] for c in CASES])
def test_keyword_parser(text: str, expected: dict) -> None:
    raw = parse_text(text, TODAY).raw
    for key, value in expected.items():
        if key == "weights":
            for code, w in value.items():
                assert raw["city_weights"].get(code) == w, (key, code, raw["city_weights"])
        elif key == "categories":
            assert set(value) <= set(raw["interest_categories"]), raw["interest_categories"]
        elif key == "amenities":
            assert set(value) <= set(raw["amenities"]), raw["amenities"]
        else:
            assert raw[key] == value, (key, raw[key])


def test_parser_does_not_invent_values() -> None:
    raw = parse_text("Хочу куда-нибудь отдохнуть", TODAY).raw
    for key in ("month", "nights", "adults", "children", "budget_byn", "visa_free_only",
                "max_flight_hours", "preferred_climate", "min_stars"):
        assert raw[key] is None, key
    assert raw["interest_categories"] == [] and raw["amenities"] == []


def test_relative_month() -> None:
    assert parse_text("в следующем месяце", TODAY).raw["month"] == 11
    assert parse_text("через два месяца", date(2026, 12, 1)).raw["month"] == 2


def test_notes_contain_fragments() -> None:
    notes = parse_text("Хочу в мае на море", TODAY).notes
    assert any("мае" in n and "5" in n for n in notes)


def test_numbers_not_confused_with_budget() -> None:
    raw = parse_text("На 10 дней, отель 4 звезды", TODAY).raw
    assert raw["budget_byn"] is None
    assert raw["nights"] == 10 and raw["min_stars"] == 4


def test_stemmer_basic_forms() -> None:
    assert stem("пляжи") == stem("пляжей") == stem("пляж")
    assert stem("горы") == stem("горах")
    assert stem("природа") == stem("природой")
    assert stems("Музеи и старинные замки") >= {"старин", "замк"}


def test_keyword_similarity_ordering() -> None:
    q = "музеи, картины и история"
    museum = "Музей Прадо. Художественная галерея с картинами Веласкеса и Гойи"
    beach = "Пляж Барселонета. Городской песчаный пляж с ресторанами"
    assert keyword_similarity(q, museum) > keyword_similarity(q, beach)
    assert 0.0 <= keyword_similarity(q, museum) <= 1.0
    assert keyword_similarity("", museum) == 0.0
    assert keyword_similarity("горы и походы", "Старый город и узкие улицы") == 0.0
