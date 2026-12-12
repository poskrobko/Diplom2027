"""Резервный разбор свободного текста туриста по ключевым словам и регулярным выражениям.

Работает без модели (graceful degradation). Возвращает «сырой» профиль того же вида, что
и LLM (см. app/services/profile_schema.py), и заметки с фрагментами текста.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

MONTH_NAMES = {
    1: "январь", 2: "февраль", 3: "март", 4: "апрель", 5: "май", 6: "июнь",
    7: "июль", 8: "август", 9: "сентябрь", 10: "октябрь", 11: "ноябрь", 12: "декабрь",
}

# Месяцы во всех падежах: «в мае», «до мая», «майские», «в июле-августе».
_MONTH_PATTERNS: list[tuple[int, str]] = [
    (1, r"январ[ьяеюё]\w*"),
    (2, r"феврал[ьяеюё]\w*"),
    (3, r"март(?:а|е|у|ом|овск\w*)?"),
    (4, r"апрел[ьяеюё]\w*"),
    (5, r"ма(?:й|я|е|ю|ем)|майск\w*"),
    (6, r"июн[ьяеюё]\w*"),
    (7, r"июл[ьяеюё]\w*"),
    (8, r"август\w*"),
    (9, r"сентябр[ьяеюё]\w*"),
    (10, r"октябр[ьяеюё]\w*"),
    (11, r"ноябр[ьяеюё]\w*"),
    (12, r"декабр[ьяеюё]\w*"),
]
_MONTH_RE = re.compile(
    r"\b(?:" + "|".join(f"(?P<m{m}>{p})" for m, p in _MONTH_PATTERNS) + r")\b"
)
_SEASONS = [
    (7, r"\bлет(?:ом|о|а|ний|нее|няя|ние|него)\b"),
    (10, r"\bосен(?:ью|ь|ний|нее|няя|ние)\b"),
    (1, r"\bзим(?:ой|а|у|ний|нее|няя|ние)\b"),
    (4, r"\bвесн(?:ой|а|у)\b|\bвесенн\w*"),
]

_NUM_WORDS = {
    "один": 1, "одна": 1, "одну": 1, "одного": 1, "одним": 1, "одной": 1,
    "два": 2, "две": 2, "двух": 2, "двумя": 2, "двое": 2, "двоих": 2, "пара": 2, "пару": 2,
    "три": 3, "трех": 3, "тремя": 3, "трое": 3, "троих": 3,
    "четыре": 4, "четырех": 4, "четырьмя": 4, "четверо": 4, "четверых": 4,
    "пять": 5, "пяти": 5, "пятью": 5, "пятеро": 5, "пятерых": 5,
    "шесть": 6, "шести": 6, "шестеро": 6, "семь": 7, "семи": 7, "восемь": 8, "восьми": 8,
    "девять": 9, "девяти": 9, "десять": 10, "десяти": 10, "одиннадцать": 11, "двенадцать": 12,
    "тринадцать": 13, "четырнадцать": 14, "четырнадцати": 14, "пятнадцать": 15, "двадцать": 20,
    "тридцать": 30,
}
_NUM = r"(?:\d{1,2}|" + "|".join(sorted(_NUM_WORDS, key=len, reverse=True)) + r")"


def _num(token: str) -> int | None:
    token = token.strip()
    if token.isdigit():
        return int(token)
    return _NUM_WORDS.get(token)


# Признаки отрицания перед ключевым словом: «без тусовок», «не люблю музеи».
_NEGATION_RE = re.compile(
    r"(?:\bбез|\bне|\bникаких|\bненавижу|\bне\s+люблю|\bне\s+нужн\w*|\bне\s+интересн\w*|\bне\s+хочу)"
    r"\s+(?:\w+\s+)?$"
)

# Интересы: шаблон → (категория достопримечательностей, критерий города).
_INTERESTS: list[tuple[str, str | None, str | None]] = [
    (
        r"\bмор(?:е|я|ю|ем|ей|ям|ях)\b|\bморск\w*|\bпляж\w*|\bпобереж\w*|\bкупат\w*|\bкупаться|"
        r"\bискупаться|\bзагора\w*|\bпозагорать",
        "beach",
        "beach",
    ),
    (r"\bмузе\w*|\bгалере\w*|\bвыставк\w*|\bкартин\w*|\bживопис\w*|\bискусств\w*", "museum", "culture"),
    (
        r"\bистори\w*|\bисторич\w*|\bархитектур\w*|\bстарин\w*|\bсредневеков\w*|\bзам(?:ок|ки|ков|кам|ках)\b|"
        r"\bкрепост\w*|\bдревн\w*|\bруин\w*|\bдостопримечательност\w*|\bэкскурси\w*|\bстар(?:ый|ые)\s+город\w*",
        "history",
        "culture",
    ),
    (r"\bхрам\w*|\bсобор\w*|\bцерк\w*|\bмонастыр\w*|\bмечет\w*|\bсвятын\w*|\bпаломн\w*", "religion", "culture"),
    (
        r"\bприрод\w*|\bгор(?:ы|ах|ам|ами|у)?\b|\bгорн(?:ый|ые|ых|ая|ое)\b|\bпоход\w*|\bозер\w*|\bозёр\w*|"
        r"\bлес(?:а|ом|у|ах|ов)?\b|\bлесн\w*|\bводопад\w*|\bзаповедн\w*|\bнациональн\w*\s+парк\w*|"
        r"\bпарк(?:и|ах|ов|ам)?\b(?!\s+развлеч)|\bтреккинг\w*|\bтрекинг\w*|\bхайкинг\w*",
        "nature",
        "nature",
    ),
    (
        r"\bтусов\w*|\bтусить|\bпотусить|\bтусич\w*|\bночн\w*\s+жизн\w*|\bночн\w*\s+клуб\w*|\bклуб(?:ы|ов|ам|ах)?\b|"
        r"\bбар(?:ы|ов|ам|ах)?\b|\bвечеринк\w*|\bдискотек\w*|\bпаб\w*",
        "nightlife",
        "nightlife",
    ),
    (
        r"\bгастроном\w*|\bкухн(?:я|ю|и|ей)\b(?!\s+в\s+номер)|\bед(?:а|ой)\b|\b(?:вкусн|местн)\w*\s+еду\b|\bресторан\w*|"
        r"\bвин(?:о|а|ом|ный|ные|одельн\w*)\b|\bрын(?:ок|ки|ков|ках)\b|\bфуд\w*|\bвкусн\w*|\bстритфуд\w*|\bдегустац\w*",
        "food",
        "gastronomy",
    ),
    (r"\bшоп+инг\w*|\bмагазин\w*|\bпокупк\w*|\bаутлет\w*", "shopping", None),
    (
        r"\bразвлечен\w*|\bаквапарк\w*|\bаттракцион\w*|\bдиснейленд\w*|\bзоопарк\w*|\bокеанариум\w*",
        "entertainment",
        None,
    ),
    (r"\bпанорам\w*|\bсмотров\w*|\bвид\w*\s+на\s+город", "viewpoint", None),
    (
        r"\bактивн\w*\s+отдых\w*|\bдайвинг\w*|\bснорклинг\w*|\bсерф\w*|\bрафтинг\w*|\bлыж\w*|\bсноуборд\w*|"
        r"\bвелосипед\w*|\bкаяк\w*|\bпараплан\w*",
        "active",
        None,
    ),
    (r"\bбезопасн\w*|\bспокойн\w*", None, "safety"),
]
_INTEREST_RES = [(re.compile(p), cat, crit) for p, cat, crit in _INTERESTS]

_FAMILY_RE = re.compile(r"\bдля\s+детей|\bдетск\w*|\bсемейн\w*\s+отдых\w*|\bс\s+семь[её]й|\bвсей\s+семь[её]й")

_CHEAP_RE = re.compile(
    r"\bнедорог\w*|\bбюджетн\w*|\bдешев\w*|\bдешёв\w*|\bэконом\w*|\bподешевле|\bне\s+дорог\w*|"
    r"\bне\s+дорого|\bбез\s+лишних\s+трат|\bсэконом\w*"
)

_MONEY_RE = re.compile(
    r"(?P<pre>\$|€)?\s*(?P<num>\d{1,3}(?:[  ]\d{3})+|\d+(?:[.,]\d+)?)\s*"
    r"(?P<mult>тысяч\w*|тыс\.?|тыщ\w*|к\b|k\b)?\s*"
    r"(?P<cur>руб\w*|br\b|byn\b|\ue000|\$|€|долл\w*|бакс\w*|usd\b|у\.\s?е\.|евро\b|eur\b|€)?"
)
_MONEY_WORDS_RE = re.compile(
    r"(?P<num>полторы|одна|две|три|четыре|пять|шесть|семь|восемь|девять|десять)?\s*"
    r"(?P<mult>тысяч[аиу]?|тыщ[аиу]?)\s*(?P<cur>руб\w*|br\b|byn\b|\ue000|долл\w*|бакс\w*|\$|usd\b|евро\b|€)"
)
_MONEY_WORD_VALUES = {
    None: 1, "одна": 1, "полторы": 1.5, "две": 2, "три": 3, "четыре": 4, "пять": 5,
    "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
}
# Ориентировочные курсы для сумм в иностранной валюте (НБРБ на 05.11.2026).
USD_TO_BYN = 2.98
EUR_TO_BYN = 3.36


@dataclass
class KeywordParseResult:
    raw: dict
    notes: list[str] = field(default_factory=list)


def normalize_text(text: str) -> str:
    t = text.lower().replace("ё", "е")
    t = re.sub(r"[‐-―−]", "-", t)
    return re.sub(r"\s+", " ", t).strip()


def _negation(text: str, start: int) -> str | None:
    """Фрагмент отрицания перед ключевым словом («без », «не люблю ») или None."""
    window = text[max(0, start - 30) : start]
    m = _NEGATION_RE.search(window)
    return window[m.start() :] if m else None


def _parse_month(t: str, today: date, notes: list[str]) -> int | None:
    m = _MONTH_RE.search(t)
    if m:
        month = next(int(k[1:]) for k, v in m.groupdict().items() if v)
        notes.append(f"«{m.group(0)}» → месяц {month} ({MONTH_NAMES[month]})")
        return month
    rel = re.search(r"\b(?:в\s+следующем\s+месяце|через\s+(?P<n>" + _NUM + r")?\s*месяц\w*)", t)
    if rel:
        n = _num(rel.group("n")) if rel.group("n") else 1
        month = (today.month - 1 + (n or 1)) % 12 + 1
        notes.append(f"«{rel.group(0)}» → месяц {month} ({MONTH_NAMES[month]})")
        return month
    if re.search(r"\bнов(?:ый|ого|ом)\s+год\w*|\bновогодн\w*", t):
        notes.append("«Новый год» → месяц 12 (декабрь)")
        return 12
    for month, pattern in _SEASONS:
        s = re.search(pattern, t)
        if s:
            notes.append(f"«{s.group(0)}» → месяц {month} ({MONTH_NAMES[month]}), уточните месяц")
            return month
    return None


def _parse_nights(t: str, notes: list[str]) -> int | None:
    m = re.search(r"\b(?P<n>" + _NUM + r")\s*-?\s*(?P<u>ноч\w*|сут\w*|дн(?:я|ей)\b|день\b)", t)
    if m and _num(m.group("n")):
        n = _num(m.group("n"))
        notes.append(f"«{m.group(0)}» → ночей {n}")
        return n
    m = re.search(r"\b(?:(?P<n>" + _NUM + r"|полторы)\s+)?недел[юиья]\b", t)
    if m and not re.search(r"через\s+(?:\w+\s+)?$", t[: m.start()]):
        word = m.group("n")
        n = 10 if word == "полторы" else 7 * (_num(word) or 1) if word else 7
        notes.append(f"«{m.group(0)}» → ночей {n}")
        return n
    if re.search(r"\bна\s+выходные\b", t):
        notes.append("«на выходные» → ночей 2")
        return 2
    if re.search(r"\bна\s+(?:целый\s+)?месяц\b", t):
        notes.append("«на месяц» → ночей 30")
        return 30
    return None


_CHILD_NOUN = r"(?:реб[её]н\w*|детьми|детей|детками|детишками|малыш\w*|сын\w*|дочк\w*|доч(?:ерью|ью|ь|ей)|младенц\w*)"
_ADULT_COMPANION = (
    r"(?:жен(?:ой|ою)|муж(?:ем)|супруг(?:ой|ом)|девушк(?:ой)|парн(?:ем)|подруг(?:ой)|друг(?:ом)|"
    r"мам(?:ой)|пап(?:ой)|бабушк(?:ой)|дедушк(?:ой)|сестр(?:ой)|брат(?:ом)|т[её]щ(?:ей)|свекров\w*|коллег(?:ой))"
)


def _parse_party(t: str, notes: list[str]) -> tuple[int | None, int | None]:
    adults: int | None = None
    children: int | None = None

    if re.search(r"\bбез\s+детей\b", t):
        children = 0
    m = re.search(r"\bс\s+(?P<n>" + _NUM + r")\s+(?:детьми|детками|реб[её]нк\w*|малыш\w*)", t)
    m = m or re.search(r"\b(?P<n>" + _NUM + r")\s+(?:детей|реб[её]нк(?:а|ом)?|детишек|малыш\w*)\b", t)
    if m and _num(m.group("n")):
        children = _num(m.group("n"))
        notes.append(f"«{m.group(0)}» → детей {children}")
    elif children is None:
        singles = re.findall(
            r"\b(?:с|и)\s+(?:маленьк\w+\s+|младш\w+\s+|старш\w+\s+)?"
            r"(?:реб[её]нк\w*|малыш\w*|сын(?:ом|ишкой)|дочк(?:ой)|доч(?:ерью|ей)|младенц\w*)",
            t,
        )
        if singles:
            children = len(singles)
            notes.append(f"«{singles[0].strip()}» → детей {children}")
        elif re.search(r"\bс\s+(?:детьми|детками|детишками)\b", t):
            children = 2
            notes.append("«с детьми» → детей 2 (число не указано, уточните)")
        elif re.search(r"\bреб[её]н(?:ок|ку)\s+\d{1,2}\s+(?:лет|год)", t):
            children = 1
            notes.append("упомянут ребёнок → детей 1")

    m = re.search(r"\b(?P<n>" + _NUM + r")\s+взросл\w*", t)
    if m and _num(m.group("n")):
        adults = _num(m.group("n"))
    elif re.search(r"\bвдво[её]м\b", t):
        # «вдвоём с сыном» — один взрослый и ребёнок.
        adults = 1 if re.search(r"\bвдво[её]м\s+с\s+" + _CHILD_NOUN, t) else 2
    elif re.search(r"\bвтро[её]м\b", t):
        adults = 3 - (children or 0) if re.search(r"\bвтро[её]м\s+с\s+" + _CHILD_NOUN, t) else 3
    elif re.search(r"\bвчетвером\b", t):
        adults = 4 - (children or 0) if children else 4
    elif re.search(r"\bвпятером\b", t):
        adults = 5 - (children or 0) if children else 5
    else:
        m = re.search(
            r"\b(?:нас|компани\w*\s+из|групп\w*\s+из|на)\s+(?P<n>" + _NUM + r")\s+(?:человек\w*|чел\b|персон\w*)",
            t,
        )
        if m and _num(m.group("n")):
            total = _num(m.group("n")) or 0
            adults = max(1, total - (children or 0))
        else:
            companions = re.findall(r"\b(?:с|и)\s+" + _ADULT_COMPANION + r"\b", t)
            if companions:
                adults = 1 + len(companions)
            elif re.search(
                r"\b(?:еду|поеду|путешествую|лечу|полечу|отдыхаю|поехать)\s+(?:один|одна|сам|сама)\b|"
                r"\bв\s+одиночку\b|\bсоло\b|\bодин\s+взрослый\b",
                t,
            ):
                adults = 1
            elif re.search(r"\bс\s+семь[её]й\b|\bвсей\s+семь[её]й\b", t):
                adults = 2
                notes.append("«с семьёй» → взрослых 2 (уточните)")
    if adults is not None and adults < 1:
        adults = 1
    if adults is not None:
        notes.append(f"взрослых: {adults}")
    return adults, children


def _parse_visa(t: str, notes: list[str]) -> bool | None:
    m = re.search(
        r"\bбез\s*виз\w*|\bбезвиз\w*|\bне\s+нужн\w*\s+виз\w*|\bвиз\w*\s+не\s+нужн\w*|"
        r"\bне\s+хочу\s+(?:оформлять\s+|делать\s+)?виз\w*|\bне\s+оформлять\s+виз\w*|\bвизу\s+не\s+(?:делать|оформлять)",
        t,
    )
    if m:
        notes.append(f"«{m.group(0)}» → только без визы")
        return True
    m = re.search(
        r"\b(?:есть|имеется|открыт\w*)\s+(?:шенген\w*|виз\w*)|\b(?:шенген\w*|виз\w*)\s+(?:есть|имеется|открыт\w*)|"
        r"\bвиз\w*\s+не\s+проблем\w*",
        t,
    )
    if m:
        notes.append(f"«{m.group(0)}» → виза не ограничивает выбор")
        return False
    return None


_RATES = {"$": USD_TO_BYN, "€": EUR_TO_BYN}


def _foreign_currency(cur: str | None) -> str:
    """«$» или «€» для суммы в иностранной валюте; пустая строка — белорусские рубли."""
    if not cur:
        return ""
    if cur.startswith("евро") or cur in ("€", "eur"):
        return "€"
    if cur.startswith(("долл", "бакс", "у.")) or cur in ("$", "usd"):
        return "$"
    return ""


def has_foreign_budget(t: str) -> bool:
    """Есть ли в тексте сумма в иностранной валюте (её пересчитывают правила, а не модель)."""
    return any(_foreign_currency(m.group("pre") or m.group("cur")) for m in _MONEY_RE.finditer(t)) or any(
        _foreign_currency(m.group("cur")) for m in _MONEY_WORDS_RE.finditer(t)
    )


def _parse_budget(t: str, notes: list[str]) -> float | None:
    candidates: list[tuple[float, str, str]] = []
    for m in _MONEY_RE.finditer(t):
        pre, cur, mult = m.group("pre"), m.group("cur"), m.group("mult")
        # Без валюты сумма принимается только после слова «бюджет».
        if not (pre or cur or "бюджет" in t[max(0, m.start() - 25) : m.start()]):
            continue
        if not (pre or cur) and re.search(r"(?:ноч|дн|час|звезд)", t[m.end() : m.end() + 8]):
            continue
        num = float(m.group("num").replace(" ", "").replace(" ", "").replace(",", "."))
        if mult:
            num *= 1000
        foreign = _foreign_currency(pre or cur)
        candidates.append((num * _RATES.get(foreign, 1), m.group(0).strip(), foreign))
    for m in _MONEY_WORDS_RE.finditer(t):
        num = _MONEY_WORD_VALUES.get(m.group("num"), 1) * 1000
        foreign = _foreign_currency(m.group("cur"))
        candidates.append((num * _RATES.get(foreign, 1), m.group(0).strip(), foreign))
    if not candidates:
        return None
    value, fragment, foreign = max(candidates, key=lambda c: c[0])
    note = f"«{fragment}» → бюджет до {round(value)} руб."
    if foreign:
        rate = str(_RATES[foreign]).replace(".", ",")
        note += f" (пересчёт по ориентировочному курсу 1 {foreign} = {rate} руб.)"
    notes.append(note)
    return round(value)


_HOURS_WORDS = r"(?:\d{1,2}(?:[.,]5)?|" + "|".join(sorted(_NUM_WORDS, key=len, reverse=True)) + r")"


def _parse_flight(t: str, notes: list[str]) -> tuple[float | None, bool]:
    limit = (
        r"(?:не\s+(?:более|больше|дольше|длиннее)|до|максимум|меньше|менее|в\s+пределах)\s+(?P<n>"
        + _HOURS_WORDS
        + r")\s*(?:-?х\s+)?(?:час\w*|ч\b)"
    )
    patterns = [
        r"(?:перел[её]т\w*|лет(?:еть|ет|ели)|в\s+пути|дорог\w*|л[её]ту)[^.!?]{0,25}?" + limit,
        limit + r"[^.!?]{0,15}?(?:перел[её]т\w*|лет\w*|л[её]ту|в\s+пути)",
    ]
    hours: float | None = None
    for p in patterns:
        m = re.search(p, t)
        if m:
            raw = m.group("n").replace(",", ".")
            hours = float(raw) if re.fullmatch(r"\d+(?:\.\d+)?", raw) else float(_num(raw) or 0) or None
            if hours:
                notes.append(f"«{m.group(0)}» → перелёт не дольше {hours:g} ч")
            break
    short = bool(
        re.search(
            r"\bнедалеко\b(?!\s+от\s+(?:центр|мор|пляж))|\bблизко\b(?!\s+к\s+(?:центр|мор|пляж))|"
            r"\bкоротк\w*\s+перел[её]т\w*|\bнедолг\w*\s+перел[её]т\w*|\bне\s+(?:долго|далеко)\s+лететь|"
            r"\bнедолго\s+лететь|\bбез\s+долгого\s+перел[её]та|\bдолг\w*\s+перел[её]т\w*\s+не",
            t,
        )
    )
    return hours, short or hours is not None


def _parse_climate(t: str, notes: list[str]) -> str | None:
    rules = [
        ("mild", r"\bне\s+(?:очень\s+|слишком\s+)?жарк\w*|\bнежарк\w*|\bбез\s+жары|\bне\s+(?:люблю|переношу)\s+жар\w*|"
                 r"\bумерен\w*|\bне\s+слишком\s+тепл\w*"),
        ("cool", r"\bпрохлад\w*|\bхолод\w*|\bснег\w*"),
        ("hot", r"\bжар\w*|\bзно\w*|\bочень\s+тепл\w*|\bпекл\w*|\bгорячее\s+солнц\w*"),
        ("warm", r"\bтепл\w*|\bсолн\w*"),
    ]
    for code, pattern in rules:
        m = re.search(pattern, t)
        if m:
            notes.append(f"«{m.group(0)}» → климат {code}")
            return code
    return None


_STAR_WORDS = {"пяти": 5, "четырех": 4, "трех": 3, "двух": 2}

_AMENITIES = [
    ("pool", r"\bбассейн\w*"),
    ("breakfast", r"\bзавтрак\w*|\bвс[её]\s+включено|\ball\s+inclusive|\bультра\s+вс[её]"),
    ("wifi", r"\bwi-?fi\b|\bвай-?фай\w*|\bинтернет\w*"),
    ("parking", r"\bпарковк\w*|\bпаркинг\w*|\bстоянк\w*"),
    ("beach_access", r"\b(?:свой|своим|собственн\w*)\s+пляж\w*|\bперв\w*\s+лини\w*"),
    ("spa", r"\bспа\b|\bspa\b|\bсауна\w*|\bмассаж\w*"),
    ("gym", r"\bспортзал\w*|\bтренаж[её]р\w*|\bфитнес\w*"),
    ("family_rooms", r"\bсемейн\w*\s+номер\w*|\bдетск\w*\s+кроват\w*"),
    ("airport_shuttle", r"\bтрансфер\w*"),
    ("kitchen", r"\bкухн\w*\s+в\s+номер\w*|\bсво\w*\s+кухн\w*|\bс\s+кухн\w*|\bапартамент\w*"),
]


def _parse_hotel(t: str, cheap: bool, notes: list[str]) -> tuple[int | None, list[str], dict[str, int]]:
    weights: dict[str, int] = {}
    min_stars: int | None = None
    m = re.search(r"\b(?P<n>[1-5])\s*(?:\*|-?\s*зв[её]зд\w*)", t) or re.search(
        r"\b(?P<w>пяти|четырех|трех|двух)\s*-?\s*зв[её]зд\w*", t
    )
    if m:
        min_stars = int(m.group("n")) if m.groupdict().get("n") else _STAR_WORDS[m.group("w")]
        notes.append(f"«{m.group(0)}» → отель от {min_stars}★")
        weights["stars"] = 4
    elif re.search(r"\bлюкс\w*|\bроскошн\w*|\bпремиальн\w*", t):
        min_stars = 5
        notes.append("«люкс» → отель от 5★")
        weights["stars"] = 5
    amenities = [code for code, p in _AMENITIES if re.search(p, t)]
    if amenities:
        weights["amenities_match"] = 4
    if re.search(r"\bв\s+центре\b|\b(?:близко|недалеко|рядом)\s+(?:к|от|с)\s+центр\w*|\bцентр\w*\s+города", t):
        weights["distance_center"] = 5
    if re.search(r"\bхорош\w*\s+(?:отел\w*|гостиниц\w*)|\bвысок\w*\s+рейтинг\w*|\bотзыв\w*", t):
        weights["rating"] = 5
    if cheap and re.search(r"\bотел\w*|\bгостиниц\w*|\bжиль\w*|\bномер\w*|\bпроживан\w*", t):
        weights["price_per_night"] = 5
    return min_stars, amenities, weights


def parse_text(text: str, today: date | None = None) -> KeywordParseResult:
    today = today or date.today()
    t = normalize_text(text)
    notes: list[str] = []

    month = _parse_month(t, today, notes)
    nights = _parse_nights(t, notes)
    adults, children = _parse_party(t, notes)
    visa = _parse_visa(t, notes)
    budget = _parse_budget(t, notes)
    max_flight, short_flight = _parse_flight(t, notes)
    climate = _parse_climate(t, notes)

    city_weights: dict[str, int] = {}
    categories: list[str] = []
    fragments: list[str] = []
    for rx, cat, crit in _INTEREST_RES:
        for m in rx.finditer(t):
            neg = _negation(t, m.start())
            if neg is not None:
                if crit:
                    city_weights[crit] = 0
                    notes.append(f"«{neg}{m.group(0)}» → критерий «{crit}» не важен")
                break
            if cat and cat not in categories:
                categories.append(cat)
            if crit and city_weights.get(crit) != 0:
                city_weights[crit] = 5
            if cat and m.group(0) not in fragments:
                fragments.append(m.group(0))
            break

    if (children or 0) > 0 or _FAMILY_RE.search(t):
        city_weights["family_friendly"] = 5
        if "family" not in categories:
            categories.append("family")
    cheap = bool(_CHEAP_RE.search(t))
    if cheap:
        city_weights["trip_cost"] = 5
    elif budget is not None:
        city_weights.setdefault("trip_cost", 4)
    if short_flight:
        city_weights["flight_time"] = 5 if max_flight is None else 4
    if climate:
        city_weights["climate_comfort"] = 4

    min_stars, amenities, hotel_weights = _parse_hotel(t, cheap, notes)

    raw = {
        "month": month,
        "nights": nights,
        "adults": adults,
        "children": children,
        "budget_byn": budget,
        "visa_free_only": visa,
        "max_flight_hours": max_flight,
        "preferred_climate": climate,
        "city_weights": city_weights,
        "interest_categories": categories,
        "interests_text": ", ".join(fragments) or None,
        "hotel_weights": hotel_weights,
        "min_stars": min_stars,
        "amenities": amenities,
    }
    return KeywordParseResult(raw=raw, notes=notes)
