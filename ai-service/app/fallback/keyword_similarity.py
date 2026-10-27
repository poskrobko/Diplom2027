"""Резервная близость интересов: совпадение основ слов + тематические группы.

Используется, когда модель эмбеддингов недоступна. Близость — число в [0, 1]:
доля основ запроса, найденных в тексте объекта, смешанная с долей общих тем
(тема — группа родственных основ, например «море/пляж/побережье»).
"""

from __future__ import annotations

from app.fallback.stemmer import stems

# Тематические группы: тема → префиксы основ. Совпадение по префиксу покрывает
# расхождения стеммера («музе»/«муз», «истор»/«историческ»); «…$» — точная основа.
CONCEPTS: dict[str, tuple[str, ...]] = {
    "beach": ("мор$", "морск", "пляж", "побереж", "купа", "песо", "песч", "залив", "лагун", "бухт", "загора", "курорт"),
    "museum": ("муз", "галере", "картин", "живопис", "выставк", "экспоз", "искусств", "художеств", "коллекц"),
    "history": (
        "истор", "древн", "средневек", "старин", "стар$", "замок", "замк", "крепост", "руин", "антич",
        "архитектур", "дворц", "дворец", "памятник", "башн", "собор",
    ),
    "religion": ("храм", "собор", "церк", "монастыр", "мечет", "святын", "базилик", "часовн", "паломн"),
    "nature": (
        "природ", "гор$", "горн", "лес$", "лесн", "озер", "водопад", "парк", "заповедн", "ущел", "долин",
        "скал", "поход", "трек",
    ),
    "viewpoint": ("панорам", "смотров", "вид$", "обзор", "высот"),
    "entertainment": ("развлеч", "аттракц", "аквапарк", "шоу", "зоопарк", "океанариум", "диснейленд"),
    "food": ("кухн", "ед$", "гастроном", "ресторан", "рын", "вин", "пив", "кофе", "блюд", "вкус", "дегустац"),
    "nightlife": ("ночн", "клуб", "бар$", "тусовк", "тус", "вечеринк", "дискотек", "паб"),
    "shopping": ("шопинг", "магазин", "покупк", "торгов", "аутлет", "сувенир", "бутик"),
    "family": ("дет$", "детск", "ребен", "семейн", "семь$"),
    "active": ("активн", "дайвинг", "серф", "рафтинг", "велосипед", "лыж", "сноуборд", "сноркл", "каяк", "спорт"),
}


def _hits(stem_: str, pattern: str) -> bool:
    # «гор$» — только точное совпадение (иначе «гор» совпадёт с «город»).
    if pattern.endswith("$"):
        return stem_ == pattern[:-1]
    return stem_.startswith(pattern) or (len(stem_) >= 4 and pattern.startswith(stem_))


def _concepts(stem_set: set[str]) -> set[str]:
    return {
        concept
        for concept, patterns in CONCEPTS.items()
        if any(_hits(s, p) for s in stem_set for p in patterns)
    }


def _stem_match(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 4 and long_.startswith(short)


def keyword_similarity(query: str, text: str) -> float:
    q = stems(query)
    t = stems(text)
    if not q or not t:
        return 0.0
    lexical = sum(1 for s in q if any(_stem_match(s, x) for x in t)) / len(q)
    qc = _concepts(q)
    if not qc:
        return round(lexical, 4)
    topical = len(qc & _concepts(t)) / len(qc)
    return round(0.5 * lexical + 0.5 * topical, 4)


def keyword_similarities(query: str, texts: list[str | None]) -> list[float]:
    return [keyword_similarity(query, t) if t else 0.0 for t in texts]
