"""Проверка обоснования на «выдуманные» факты: города и числа в тексте ⊂ входных данных."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.fallback.stemmer import stem

# Встроенный список известных туристических городов (русские названия). Упоминание любого из них,
# кроме городов входа, — признак выдумки. Неоднозначные короткие названия (Бар, Тур, Кос) не включены.
GAZETTEER: tuple[str, ...] = (
    "Москва", "Санкт-Петербург", "Петербург", "Сочи", "Казань", "Калининград", "Владивосток", "Новосибирск",
    "Екатеринбург", "Нижний Новгород", "Анапа", "Геленджик", "Ялта", "Севастополь", "Минск", "Брест", "Гродно",
    "Тбилиси", "Батуми", "Кутаиси", "Степанцминда", "Казбеги", "Ереван", "Дилижан", "Баку", "Ташкент",
    "Самарканд", "Бухара", "Бишкек", "Алматы", "Астана", "Стамбул", "Анталья", "Аланья", "Бодрум", "Кемер",
    "Белек", "Сиде", "Мармарис", "Фетхие", "Измир", "Анкара", "Гёреме", "Каппадокия", "Хургада",
    "Шарм-эль-Шейх", "Каир", "Луксор", "Александрия", "Дубай", "Абу-Даби", "Рас-эль-Хайма", "Шарджа", "Доха",
    "Маскат", "Будва", "Котор", "Улцинь", "Тиват", "Подгорица", "Рим", "Флоренция", "Венеция", "Неаполь",
    "Милан", "Верона", "Болонья", "Палермо", "Турин", "Барселона", "Мадрид", "Малага", "Пальма-де-Майорка",
    "Санта-Крус-де-Тенерифе", "Тенерифе", "Севилья", "Валенсия", "Гранада", "Ибица", "Лиссабон", "Порту",
    "Париж", "Ницца", "Канны", "Марсель", "Лион", "Монако", "Лондон", "Эдинбург", "Дублин", "Берлин",
    "Мюнхен", "Гамбург", "Франкфурт", "Вена", "Зальцбург", "Цюрих", "Женева", "Прага", "Карловы Вары",
    "Будапешт", "Варшава", "Краков", "Гданьск", "Вильнюс", "Рига", "Юрмала", "Таллин", "Хельсинки",
    "Стокгольм", "Осло", "Копенгаген", "Амстердам", "Брюссель", "Брюгге", "Афины", "Салоники", "Ираклион",
    "Ларнака", "Лимасол", "Пафос", "Айя-Напа", "Сплит", "Дубровник", "Загреб", "Белград", "Любляна",
    "Бухарест", "Варна", "Бургас", "София", "Тель-Авив", "Иерусалим", "Эйлат", "Тунис", "Хаммамет", "Сусс",
    "Марракеш", "Касабланка", "Агадир", "Бангкок", "Пхукет", "Паттайя", "Денпасар", "Сингапур",
    "Куала-Лумпур", "Токио", "Киото", "Пекин", "Шанхай", "Гонконг", "Сеул", "Дели", "Мале", "Нью-Йорк",
    "Майами", "Лос-Анджелес", "Канкун", "Гавана", "Рио-де-Жанейро", "Буэнос-Айрес",
)

# Город вылета — упоминание всегда допустимо.
ALWAYS_ALLOWED: tuple[str, ...] = ("Минск",)

_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё]+(?:-[A-Za-zА-Яа-яЁё]+)*")
_NUMBER_RE = re.compile(r"(?<![\w.,])\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?(?![\w])|\d+(?:[.,]\d+)?")
_SENTENCE_RE = re.compile(r"[^.!?…]+[.!?…]+")


def _stem_word(word: str) -> str:
    return "-".join(stem(part) for part in word.lower().replace("ё", "е").split("-"))


def name_key(name: str) -> tuple[str, ...]:
    return tuple(_stem_word(w) for w in _WORD_RE.findall(name))


def city_aliases(name: str) -> list[str]:
    """«Степанцминда (Казбеги)» → ["Степанцминда", "Казбеги"]; иначе — само название."""
    parts = [p.strip() for p in re.split(r"[()]", name) if p.strip()]
    return parts or [name]


def extract_numbers(text: str) -> list[float]:
    out = []
    for m in _NUMBER_RE.finditer(text):
        raw = re.sub(r"[   ]", "", m.group(0)).replace(",", ".")
        try:
            out.append(float(raw))
        except ValueError:
            continue
    return out


def _variants(x: float) -> set[float]:
    """Допустимые записи числа входа: само число и его округления до 0–4 знаков."""
    return {round(float(x), k) for k in range(5)} | {round(float(x), 6)}


@dataclass(frozen=True)
class Facts:
    """Что разрешено упоминать: ключи названий городов и числа."""

    allowed_city_keys: frozenset[tuple[str, ...]]
    forbidden_cities: tuple[tuple[str, tuple[str, ...]], ...]  # (название, ключ)
    numbers: frozenset[float]
    leader_keys: tuple[tuple[str, ...], ...]

    @classmethod
    def build(
        cls,
        allowed_cities: Iterable[str],
        numbers: Iterable[float],
        leader: str,
        known_cities: Iterable[str] = (),
    ) -> Facts:
        allowed: set[tuple[str, ...]] = set()
        for name in [*allowed_cities, *ALWAYS_ALLOWED]:
            for alias in city_aliases(name):
                key = name_key(alias)
                if key:
                    allowed.add(key)
                    # «Санкт-Петербург» разрешает и «Петербург», «Пальма-де-Майорка» — «Майорка».
                    for word in key:
                        for part in word.split("-"):
                            if len(part) >= 4:
                                allowed.add((part,))
        forbidden: dict[tuple[str, ...], str] = {}
        for name in [*GAZETTEER, *known_cities]:
            for alias in city_aliases(name):
                key = name_key(alias)
                if key and key not in allowed:
                    forbidden.setdefault(key, alias)
        nums: set[float] = set()
        for x in numbers:
            nums |= _variants(x)
        leader_keys = tuple(k for a in city_aliases(leader) if (k := name_key(a)))
        return cls(frozenset(allowed), tuple((n, k) for k, n in forbidden.items()), frozenset(nums), leader_keys)


def capitalized_windows(text: str, size: int) -> set[tuple[str, ...]]:
    """Ключи последовательностей из size слов, первое из которых — с заглавной буквы."""
    words = _WORD_RE.findall(text)
    out = set()
    for i in range(len(words) - size + 1):
        if words[i][:1].isupper():
            out.add(tuple(_stem_word(w) for w in words[i : i + size]))
    return out


def _all_windows(text: str, size: int) -> set[tuple[str, ...]]:
    words = _WORD_RE.findall(text)
    return {tuple(_stem_word(w) for w in words[i : i + size]) for i in range(len(words) - size + 1)}


def check_text(text: str, facts: Facts, min_sentences: int = 3, max_sentences: int = 9) -> list[str]:
    """Нарушения (пустой список — текст прошёл проверку)."""
    problems: list[str] = []
    stripped = text.strip()
    if not stripped:
        return ["пустой текст"]
    letters = [c for c in stripped if c.isalpha()]
    if letters and sum("а" <= c.lower() <= "я" or c.lower() == "ё" for c in letters) / len(letters) < 0.8:
        problems.append("текст должен быть на русском языке")
    if len(stripped) > 2000:
        problems.append("текст слишком длинный")
    sentences = len(_SENTENCE_RE.findall(stripped + ("" if stripped[-1] in ".!?…" else ".")))
    if not min_sentences <= sentences <= max_sentences:
        problems.append(f"нужно 4–7 предложений, а получилось {sentences}")

    windows: dict[int, set[tuple[str, ...]]] = {}
    invented = []
    for name, key in facts.forbidden_cities:
        size = len(key)
        if size not in windows:
            windows[size] = capitalized_windows(stripped, size)
        if key in windows[size]:
            invented.append(name)
    if invented:
        problems.append("упомянуты города, которых нет во входных данных: " + ", ".join(sorted(set(invented))))

    bad_numbers = []
    for x in extract_numbers(stripped):
        if not any(abs(x - a) <= 1e-9 for a in facts.numbers):
            bad_numbers.append(x)
    if bad_numbers:
        shown = ", ".join(f"{x:g}" for x in bad_numbers[:5])
        problems.append(f"числа, которых нет во входных данных: {shown}")

    if facts.leader_keys and not any(k in _all_windows(stripped, len(k)) for k in facts.leader_keys):
        problems.append("не назван лидер рейтинга")

    # Города рейтинга уже прошли все жёсткие ограничения, поэтому утверждение
    # «превышает бюджет / нужна виза / перелёт дольше лимита» о них заведомо ложно.
    # Предложения про исключённые направления (со словами «исключ…», «не подошл…») допустимы.
    for sentence in _SENTENCE_SPLIT_RE.split(stripped):
        low = sentence.lower()
        if _EXCLUDED_RE.search(low):
            continue
        if any(p.search(low) for p in _VIOLATION_RES):
            problems.append(
                "утверждается нарушение ограничения (бюджет, виза или перелёт) для города из рейтинга, "
                "хотя все города рейтинга удовлетворяют ограничениям: «" + sentence.strip()[:120] + "»"
            )
            break
    return problems


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
_EXCLUDED_RE = re.compile(r"исключ|не\s+подошл|отсеян|не\s+вошл|не\s+прошл")
_VIOLATION_RES = (
    re.compile(r"превыша\w*\s+(?:\w+\s+){0,3}бюджет"),
    re.compile(r"(?:выше|больше|сверх|за\s+пределами|вне)\s+(?:\w+\s+){0,2}бюджет"),
    re.compile(r"не\s+укладыва\w*\s+(?:\w+\s+){0,3}бюджет"),
    re.compile(r"(?:нужн\w*|требует\w*|требуется|необходим\w*|понадобит\w*)\s+(?:\w+\s+){0,2}виз[аыу]"),
    re.compile(r"перел[её]т\w*\s+(?:\w+\s+){0,3}(?:дольше|длиннее|превыша)"),
)
