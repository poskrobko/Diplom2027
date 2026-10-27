"""Проверка демонстрационных данных seed/*.json перед загрузкой.

Запуск: python seed\\validate.py
Проверяет структуру и типы полей, диапазоны (CHECK из 02-db-schema.md), уникальность
ключей и названий, ссылочную целостность, полноту климата и объёмы из 07-seed-format.md.
Код возврата 0 — ошибок нет, 1 — есть ошибки.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SEED = Path(__file__).resolve().parent
SHARED = SEED.parent / "shared"

# Объёмы из контракта 07-seed-format.md
VOLUME_COUNTRIES = (8, 10)
VOLUME_CITIES = (30, 36)
VOLUME_HOTELS_PER_CITY = (5, 6)
VOLUME_ATTRACTIONS_PER_CITY = (10, 12)

# Порог «явно не тот город» для координат (ловит перепутанные широту/долготу)
MAX_ATTRACTION_KM = 350.0
MAX_HOTEL_KM = 100.0

DAY = r"(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)"
DAYS = rf"{DAY}(?:-{DAY})?(?:,{DAY}(?:-{DAY})?)*"
TIME = r"(?:[01]\d|2[0-4]):[0-5]\d"
SPANS = rf"{TIME}-{TIME}(?:,{TIME}-{TIME})*"
OSM_RULE = re.compile(rf"^(?:24/7|{DAYS} (?:{SPANS}|off)|{SPANS})$")
CITY_KEY = re.compile(r"^[a-z][a-z0-9_]*$")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")


R = Report()


def load(name: str, base: Path = SEED):
    path = base / name
    if not path.exists():
        R.err(name, "файл не найден")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        R.err(name, f"не удалось разобрать JSON в UTF-8: {exc}")
        return None
    return data


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def fits_numeric(v: float, precision: int, scale: int) -> bool:
    """Помещается ли значение в numeric(precision, scale) без потери знаков."""
    if abs(v) >= 10 ** (precision - scale):
        return False
    return abs(round(v, scale) - v) < 1e-9


def check_fields(where: str, obj, required: dict[str, tuple]) -> bool:
    """required: поле -> (допустимые типы-проверки...). Возвращает False, если объект непригоден."""
    if not isinstance(obj, dict):
        R.err(where, "элемент должен быть объектом")
        return False
    missing = [k for k in required if k not in obj]
    extra = [k for k in obj if k not in required]
    if missing:
        R.err(where, f"нет полей: {', '.join(missing)}")
    if extra:
        R.err(where, f"лишние поля: {', '.join(extra)}")
    ok = not missing
    for key, kinds in required.items():
        if key not in obj:
            continue
        v = obj[key]
        if not any(kind(v) for kind in kinds):
            R.err(where, f"поле {key}: недопустимый тип/значение {v!r}")
            ok = False
    return ok


def nonempty_str(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def any_str(v) -> bool:
    return isinstance(v, str)


def is_null(v) -> bool:
    return v is None


def is_list(v) -> bool:
    return isinstance(v, list)


def is_dict(v) -> bool:
    return isinstance(v, dict)


def check_range(where: str, field: str, v, lo=None, hi=None, lo_strict=False, numeric=None) -> None:
    if not is_num(v):
        return
    if lo is not None and (v <= lo if lo_strict else v < lo):
        R.err(where, f"{field}={v} меньше допустимого ({'>' if lo_strict else '≥'} {lo})")
    if hi is not None and v > hi:
        R.err(where, f"{field}={v} больше допустимого (≤ {hi})")
    if numeric and not fits_numeric(v, *numeric):
        R.err(where, f"{field}={v} не помещается в numeric{numeric}")


def check_coords(where: str, lat, lon, nullable: bool) -> None:
    if lat is None or lon is None:
        if not nullable:
            R.err(where, "координаты обязательны")
        elif (lat is None) != (lon is None):
            R.err(where, "широта и долгота задаются вместе")
        return
    check_range(where, "latitude", lat, -90, 90, numeric=(9, 6))
    check_range(where, "longitude", lon, -180, 180, numeric=(9, 6))


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def sentences(text: str) -> int:
    # Грубый подсчёт: сокращения вида «н. э.», «г.» дают погрешность, поэтому только предупреждение
    return len([s for s in re.split(r"(?<=[.!?…])\s+(?=[A-ZА-ЯЁ«\"0-9])", text.strip()) if s])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    reference = load("reference.json", SHARED)
    criteria = load("criteria.json", SHARED)
    if reference is None or criteria is None:
        return finish({})
    categories = {c["code"] for c in reference["attraction_categories"]}
    amenities = {a["code"] for a in reference["amenities"]}
    visa_codes = {v["code"] for v in reference["visa_regimes"]}
    expert_codes = [c["code"] for c in criteria if c.get("value_source") == "expert" and c.get("level") == "city"]

    if (SEED / "criteria.json").exists():
        R.warn("criteria.json", "критерии читаются из shared/criteria.json, копию в seed/ держать не нужно")

    files = {n: load(n) for n in ("countries.json", "cities.json", "climate.json", "hotels.json", "attractions.json")}
    for n, data in files.items():
        if data is not None and not isinstance(data, list):
            R.err(n, "верхний уровень должен быть массивом объектов")
            files[n] = None

    # ---- Страны
    countries = files["countries.json"] or []
    iso_seen, cname_seen = Counter(), Counter()
    country_iso: set[str] = set()
    for i, c in enumerate(countries):
        w = f"countries.json[{i}]"
        if not check_fields(w, c, {"iso_code": (nonempty_str,), "name": (nonempty_str,),
                                   "visa_regime": (nonempty_str,), "currency_code": (nonempty_str,),
                                   "description": (any_str,)}):
            continue
        w = f"countries.json[{c['iso_code']}]"
        if not re.fullmatch(r"[A-Z]{2}", c["iso_code"]):
            R.err(w, "iso_code — две заглавные латинские буквы (ISO 3166-1 alpha-2)")
        if not re.fullmatch(r"[A-Z]{3}", c["currency_code"]):
            R.err(w, "currency_code — три заглавные латинские буквы (ISO 4217)")
        if c["visa_regime"] not in visa_codes:
            R.err(w, f"visa_regime «{c['visa_regime']}» не из справочника {sorted(visa_codes)}")
        iso_seen[c["iso_code"]] += 1
        cname_seen[c["name"]] += 1
        country_iso.add(c["iso_code"])
    for k, n in iso_seen.items():
        if n > 1:
            R.err("countries.json", f"iso_code {k} повторяется {n} раз")
    for k, n in cname_seen.items():
        if n > 1:
            R.err("countries.json", f"название «{k}» повторяется {n} раз")

    # ---- Города
    cities = files["cities.json"] or []
    city_by_key: dict[str, dict] = {}
    key_seen, name_in_country = Counter(), Counter()
    for i, c in enumerate(cities):
        w = f"cities.json[{i}]"
        if not check_fields(w, c, {"key": (nonempty_str,), "country_iso": (nonempty_str,), "name": (nonempty_str,),
                                   "latitude": (is_num,), "longitude": (is_num,), "description": (any_str,),
                                   "avg_daily_cost_usd": (is_num,), "flight_price_usd": (is_num,),
                                   "flight_hours": (is_num,), "scores": (is_dict,)}):
            continue
        w = f"cities.json[{c['key']}]"
        if not CITY_KEY.fullmatch(c["key"]):
            R.err(w, "key — латиница в нижнем регистре, цифры и «_»")
        key_seen[c["key"]] += 1
        name_in_country[(c["country_iso"], c["name"])] += 1
        if c["country_iso"] not in country_iso:
            R.err(w, f"страна {c['country_iso']} отсутствует в countries.json")
        check_coords(w, c["latitude"], c["longitude"], nullable=False)
        check_range(w, "avg_daily_cost_usd", c["avg_daily_cost_usd"], 0, lo_strict=True, numeric=(8, 2))
        check_range(w, "flight_price_usd", c["flight_price_usd"], 0, numeric=(8, 2))
        check_range(w, "flight_hours", c["flight_hours"], 0, 24, lo_strict=True, numeric=(4, 1))
        n_sent = sentences(c["description"])
        if not 3 <= n_sent <= 5:
            R.warn(w, f"описание — {n_sent} предложений, по контракту 3–5")
        scores = c["scores"]
        if set(scores) != set(expert_codes):
            R.err(w, f"scores: нужны ровно коды {expert_codes}, есть {sorted(scores)}")
        for code, v in scores.items():
            if not is_num(v):
                R.err(w, f"scores.{code}: не число")
            else:
                check_range(w, f"scores.{code}", v, 0, 10, numeric=(3, 1))
        nums = [v for v in scores.values() if is_num(v)]
        if nums and len(set(nums)) <= 2:
            R.warn(w, "экспертные оценки почти не различаются")
        # При дубликате ключа ссылки проверяются по первой записи, иначе ошибки размножаются
        city_by_key.setdefault(c["key"], c)
    for k, n in key_seen.items():
        if n > 1:
            R.err("cities.json", f"key {k} повторяется {n} раз")
    for (iso, name), n in name_in_country.items():
        if n > 1:
            R.err("cities.json", f"город «{name}» в стране {iso} повторяется {n} раз")

    # ---- Климат
    climate = files["climate.json"] or []
    months_by_city: dict[str, Counter] = defaultdict(Counter)
    sea_by_city: dict[str, set] = defaultdict(set)
    for i, r in enumerate(climate):
        w = f"climate.json[{i}]"
        if not check_fields(w, r, {"city_key": (nonempty_str,), "month": (is_int,), "avg_temp_c": (is_num,),
                                   "precipitation_mm": (is_num,), "sea_temp_c": (is_num, is_null)}):
            continue
        w = f"climate.json[{r['city_key']}/{r['month']}]"
        if r["city_key"] not in city_by_key:
            R.err(w, "город отсутствует в cities.json")
        check_range(w, "month", r["month"], 1, 12)
        check_range(w, "avg_temp_c", r["avg_temp_c"], -60, 50, numeric=(4, 1))
        check_range(w, "precipitation_mm", r["precipitation_mm"], 0, 2000, numeric=(5, 1))
        if r["sea_temp_c"] is not None:
            check_range(w, "sea_temp_c", r["sea_temp_c"], -2, 40, numeric=(4, 1))
        months_by_city[r["city_key"]][r["month"]] += 1
        sea_by_city[r["city_key"]].add(r["sea_temp_c"] is None)
    for key in city_by_key:
        months = months_by_city.get(key, Counter())
        dup = [m for m, n in months.items() if n > 1]
        if dup:
            R.err(f"climate.json[{key}]", f"месяцы повторяются: {sorted(dup)}")
        if set(months) != set(range(1, 13)):
            missing = sorted(set(range(1, 13)) - set(months))
            R.err(f"climate.json[{key}]", f"нужно ровно 12 месяцев, нет: {missing}")
        if len(sea_by_city.get(key, set())) > 1:
            R.warn(f"climate.json[{key}]", "температура моря задана не для всех месяцев")

    # ---- Отели
    hotels = files["hotels.json"] or []
    hotels_by_city: Counter = Counter()
    hotel_names: Counter = Counter()
    for i, h in enumerate(hotels):
        w = f"hotels.json[{i}]"
        if not check_fields(w, h, {"city_key": (nonempty_str,), "name": (nonempty_str,), "stars": (is_int,),
                                   "rating": (is_num,), "price_per_night_usd": (is_num,),
                                   "distance_center_km": (is_num,), "latitude": (is_num, is_null),
                                   "longitude": (is_num, is_null), "description": (any_str,),
                                   "amenities": (is_list,)}):
            continue
        w = f"hotels.json[{h['city_key']}/{h['name']}]"
        city = city_by_key.get(h["city_key"])
        if city is None:
            R.err(w, "город отсутствует в cities.json")
        hotels_by_city[h["city_key"]] += 1
        hotel_names[(h["city_key"], h["name"])] += 1
        check_range(w, "stars", h["stars"], 1, 5)
        check_range(w, "rating", h["rating"], 0, 10, numeric=(3, 1))
        check_range(w, "price_per_night_usd", h["price_per_night_usd"], 0, lo_strict=True, numeric=(8, 2))
        check_range(w, "distance_center_km", h["distance_center_km"], 0, numeric=(5, 2))
        check_coords(w, h["latitude"], h["longitude"], nullable=True)
        codes = h["amenities"]
        bad = [a for a in codes if a not in amenities]
        if bad:
            R.err(w, f"неизвестные удобства: {bad}")
        if len(codes) != len(set(codes)):
            R.err(w, "удобства повторяются")
        if city and is_num(h["latitude"]) and is_num(h["longitude"]):
            d = haversine_km(city["latitude"], city["longitude"], h["latitude"], h["longitude"])
            if d > MAX_HOTEL_KM:
                R.err(w, f"координаты в {d:.0f} км от города — проверьте широту/долготу")
            elif is_num(h["distance_center_km"]) and abs(d - h["distance_center_km"]) > max(1.0, 0.5 * d):
                R.warn(w, f"distance_center_km={h['distance_center_km']} расходится с координатами (~{d:.1f} км)")
    for (ck, name), n in hotel_names.items():
        if n > 1:
            R.err("hotels.json", f"отель «{name}» в городе {ck} повторяется {n} раз")

    # ---- Достопримечательности
    attractions = files["attractions.json"] or []
    attr_by_city: Counter = Counter()
    attr_names: Counter = Counter()
    cats_by_city: dict[str, set] = defaultdict(set)
    for i, a in enumerate(attractions):
        w = f"attractions.json[{i}]"
        if not check_fields(w, a, {"city_key": (nonempty_str,), "name": (nonempty_str,), "category": (nonempty_str,),
                                   "description": (nonempty_str,), "latitude": (is_num, is_null),
                                   "longitude": (is_num, is_null), "visit_duration_min": (is_int,),
                                   "price_usd": (is_num,), "popularity": (is_int,),
                                   "opening_hours": (nonempty_str, is_null)}):
            continue
        w = f"attractions.json[{a['city_key']}/{a['name']}]"
        city = city_by_key.get(a["city_key"])
        if city is None:
            R.err(w, "город отсутствует в cities.json")
        attr_by_city[a["city_key"]] += 1
        attr_names[(a["city_key"], a["name"])] += 1
        cats_by_city[a["city_key"]].add(a["category"])
        if a["category"] not in categories:
            R.err(w, f"категория «{a['category']}» не из справочника")
        check_range(w, "visit_duration_min", a["visit_duration_min"], 0, 32767, lo_strict=True)
        check_range(w, "price_usd", a["price_usd"], 0, numeric=(7, 2))
        check_range(w, "popularity", a["popularity"], 1, 10)
        check_coords(w, a["latitude"], a["longitude"], nullable=True)
        oh = a["opening_hours"]
        if isinstance(oh, str):
            for rule in oh.split("; "):
                if not OSM_RULE.fullmatch(rule):
                    R.err(w, f"opening_hours «{oh}»: фрагмент «{rule}» не похож на формат OSM")
        n_sent = sentences(a["description"])
        if not 2 <= n_sent <= 4:
            R.warn(w, f"описание — {n_sent} предложений, по контракту 2–4")
        if city and is_num(a["latitude"]) and is_num(a["longitude"]):
            d = haversine_km(city["latitude"], city["longitude"], a["latitude"], a["longitude"])
            if d > MAX_ATTRACTION_KM:
                R.err(w, f"координаты в {d:.0f} км от города — проверьте широту/долготу")
    for (ck, name), n in attr_names.items():
        if n > 1:
            R.err("attractions.json", f"достопримечательность «{name}» в городе {ck} повторяется {n} раз")
    for key in city_by_key:
        if len(cats_by_city.get(key, set())) < 4:
            R.warn(f"attractions.json[{key}]", "меньше четырёх разных категорий")

    # ---- Объёмы
    def volume(what: str, n: int, bounds: tuple[int, int]) -> None:
        lo, hi = bounds
        if n < lo:
            R.err("объём", f"{what}: {n}, нужно не меньше {lo}")
        elif n > hi:
            R.warn("объём", f"{what}: {n}, по контракту не больше {hi}")

    volume("стран", len(countries), VOLUME_COUNTRIES)
    volume("городов", len(cities), VOLUME_CITIES)
    for key in city_by_key:
        volume(f"отелей в {key}", hotels_by_city.get(key, 0), VOLUME_HOTELS_PER_CITY)
        volume(f"достопримечательностей в {key}", attr_by_city.get(key, 0), VOLUME_ATTRACTIONS_PER_CITY)
    used = {c["country_iso"] for c in cities if isinstance(c, dict) and "country_iso" in c}
    for iso in sorted(country_iso - used):
        R.warn("countries.json", f"у страны {iso} нет городов")

    summary = {
        "Страны": len(countries),
        "Города": len(cities),
        "Записи климата": len(climate),
        "Отели": len(hotels),
        "Достопримечательности": len(attractions),
        "Визовые режимы": dict(Counter(c.get("visa_regime") for c in countries if isinstance(c, dict))),
        "Категории достопримечательностей": dict(Counter(a.get("category") for a in attractions if isinstance(a, dict))),
        "Звёздность отелей": dict(sorted(Counter(h.get("stars") for h in hotels if isinstance(h, dict)).items())),
    }
    return finish(summary)


def finish(summary: dict) -> int:
    print("Проверка демонстрационных данных (seed/)")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    if R.warnings:
        print(f"\nПредупреждения ({len(R.warnings)}):")
        for w in R.warnings:
            print(f"  - {w}")
    if R.errors:
        print(f"\nОшибки ({len(R.errors)}):")
        for e in R.errors:
            print(f"  - {e}")
        print("\nИтог: данные НЕ прошли проверку.")
        return 1
    print("\nИтог: ошибок нет.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
