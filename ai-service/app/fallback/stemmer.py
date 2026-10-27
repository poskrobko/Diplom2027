"""Стеммер русского языка (алгоритм Портера, вариант Snowball) — без внешних зависимостей.

Используется резервными алгоритмами вместо лемматизатора: слова «музеи», «музеев», «музей»
сводятся к одной основе «музе».
"""

from __future__ import annotations

import re
from functools import lru_cache

_VOWELS = "аеиоуыэюя"

_PERFECTIVE_1 = ("вшись", "вши", "в")  # после а/я
_PERFECTIVE_2 = ("ившись", "ывшись", "ивши", "ывши", "ив", "ыв")
_REFLEXIVE = ("ся", "сь")
_ADJECTIVE = (
    "ими", "ыми", "его", "ого", "ему", "ому", "ее", "ие", "ые", "ое", "ей", "ий", "ый", "ой",
    "ем", "им", "ым", "ом", "их", "ых", "ую", "юю", "ая", "яя", "ою", "ею",
)
_PARTICIPLE_1 = ("ем", "нн", "вш", "ющ", "щ")  # после а/я
_PARTICIPLE_2 = ("ивш", "ывш", "ующ")
_VERB_1 = ("ла", "на", "ете", "йте", "ли", "й", "л", "ем", "н", "ло", "но", "ет", "ют", "ны", "ть", "ешь", "нно")
_VERB_2 = (
    "ила", "ыла", "ена", "ейте", "уйте", "ите", "или", "ыли", "ей", "уй", "ил", "ыл", "им", "ым",
    "ен", "ило", "ыло", "ено", "ят", "ует", "уют", "ит", "ыт", "ены", "ить", "ыть", "ишь", "ую", "ю",
)
_NOUN = (
    "иями", "ями", "ами", "ией", "иям", "ием", "иях", "ев", "ов", "ие", "ье", "еи", "ии", "ей", "ой",
    "ий", "ям", "ем", "ам", "ом", "ах", "ях", "ию", "ью", "ия", "ья", "а", "е", "и", "й", "о", "у",
    "ы", "ь", "ю", "я",
)
_SUPERLATIVE = ("ейше", "ейш")
_DERIVATIONAL = ("ость", "ост")


def _by_len(suffixes: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted(suffixes, key=len, reverse=True))


_PERFECTIVE_1, _PERFECTIVE_2 = _by_len(_PERFECTIVE_1), _by_len(_PERFECTIVE_2)
_ADJECTIVE, _PARTICIPLE_1, _PARTICIPLE_2 = _by_len(_ADJECTIVE), _by_len(_PARTICIPLE_1), _by_len(_PARTICIPLE_2)
_VERB_1, _VERB_2, _NOUN = _by_len(_VERB_1), _by_len(_VERB_2), _by_len(_NOUN)


def _regions(word: str) -> tuple[int, int]:
    """Начала областей RV и R2."""
    rv = len(word)
    for i, ch in enumerate(word):
        if ch in _VOWELS:
            rv = i + 1
            break

    def r_after(start: int) -> int:
        for i in range(start + 1, len(word)):
            if word[i] not in _VOWELS and word[i - 1] in _VOWELS:
                return i + 1
        return len(word)

    r1 = r_after(0)
    r2 = r_after(r1)
    return rv, r2


def _strip(rv_part: str, group1: tuple[str, ...], group2: tuple[str, ...] = ()) -> str | None:
    """Удаляет самое длинное окончание; для group1 требуется предшествующая а/я."""
    found: list[str] = []
    for s in group1:  # группы отсортированы по убыванию длины
        if rv_part.endswith(s) and len(rv_part) > len(s) and rv_part[-len(s) - 1] in "ая":
            found.append(s)
            break
    for s in group2:
        if rv_part.endswith(s):
            found.append(s)
            break
    if not found:
        return None
    return rv_part[: -len(max(found, key=len))]


def _step1(rv_part: str) -> str:
    res = _strip(rv_part, _PERFECTIVE_1, _PERFECTIVE_2)
    if res is not None:
        return res
    for s in _REFLEXIVE:
        if rv_part.endswith(s):
            rv_part = rv_part[: -len(s)]
            break
    # Прилагательное (с необязательным причастием перед ним).
    adj = _strip(rv_part, (), _ADJECTIVE)
    if adj is not None:
        part = _strip(adj, _PARTICIPLE_1, _PARTICIPLE_2)
        return part if part is not None else adj
    verb = _strip(rv_part, _VERB_1, _VERB_2)
    if verb is not None:
        return verb
    noun = _strip(rv_part, (), _NOUN)
    return noun if noun is not None else rv_part


@lru_cache(maxsize=20_000)
def stem(word: str) -> str:
    word = word.lower().replace("ё", "е")
    if not re.fullmatch(r"[а-я]+", word):
        return word
    rv, r2 = _regions(word)
    if rv >= len(word):
        return word
    prefix, rv_part = word[:rv], word[rv:]
    rv_part = _step1(rv_part)
    if rv_part.endswith("и"):
        rv_part = rv_part[:-1]
    word2 = prefix + rv_part
    # Шаг 3: словообразовательное окончание в R2.
    for s in _DERIVATIONAL:
        if word2.endswith(s) and len(word2) - len(s) >= r2:
            word2 = word2[: -len(s)]
            break
    rv_part = word2[rv:]
    # Шаг 4.
    for s in _SUPERLATIVE:
        if rv_part.endswith(s):
            rv_part = rv_part[: -len(s)]
            break
    if rv_part.endswith("нн") or rv_part.endswith("ь"):
        rv_part = rv_part[:-1]
    return prefix + rv_part


_TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)

_STOPWORDS_TEXT = """
    и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне
    было вот от меня еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до
    вас нибудь опять уж вам ведь там потом себя ничего ей может они тут где есть надо ней для мы
    тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот того потому
    этого какой совсем ним здесь этом один почти мой тем чтобы нее сейчас были куда зачем всех
    никогда можно при наконец два об другой хоть после над больше тот через эти нас про всего них
    какая много разве три эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя такой
    им более всегда конечно всю между хочу хотим хотелось хотел хотела хотели люблю любим нравится
    нравятся очень интересно интересует интересуют посмотреть увидеть побывать сходить съездить
    поехать место места город города года год
"""
STOPWORDS = frozenset(_STOPWORDS_TEXT.split())


def tokenize(text: str) -> list[str]:
    return [t.lower().replace("ё", "е") for t in _TOKEN_RE.findall(text)]


def stems(text: str, min_len: int = 3) -> set[str]:
    out: set[str] = set()
    for tok in tokenize(text):
        if tok in STOPWORDS or len(tok) < min_len:
            continue
        s = stem(tok)
        if len(s) >= min_len:
            out.add(s)
    return out
