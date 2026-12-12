"""Сборка seed/*.json из компактных описаний data_a/b/c. Отели генерируются детерминированно."""
import json
import math
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import data_a, data_b, data_c  # noqa: E402

OUT = Path(sys.argv[1])

# Исходные оценки цен в data_a/b/c — в долларах; в seed/*.json попадают белорусские рубли (курс НБРБ на 05.11.2026).
USD_TO_BYN = 2.98


def byn(usd):
    return float(int(usd * USD_TO_BYN + 0.5))

COUNTRIES = [
    dict(iso_code="RU", name="Россия", visa_regime="none", currency_code="RUB",
         description="Союзное государство: граждане Беларуси въезжают по паспорту без виз и миграционных ограничений для туристов. Короткие перелёты в Москву и Санкт-Петербург, черноморский курорт Сочи и многонациональная Казань. Привычный язык и расчёты в рублях; карты, выпущенные в Беларуси, как правило, работают."),
    dict(iso_code="GE", name="Грузия", visa_regime="none", currency_code="GEL",
         description="Безвизовый въезд для граждан Беларуси на срок до одного года. Сочетание гор Большого Кавказа, черноморских курортов, древних монастырей и знаменитой кухни и вина. Цены умеренные, отношение к туристам доброжелательное."),
    dict(iso_code="AM", name="Армения", visa_regime="none", currency_code="AMD",
         description="Член ЕАЭС: граждане Беларуси въезжают без визы. Страна раннехристианских монастырей, горных пейзажей и озера Севан; моря нет. Безопасно, недорого, русский язык широко понимают."),
    dict(iso_code="TR", name="Турция", visa_regime="none", currency_code="TRY",
         description="Безвизовый режим для граждан Беларуси для туристических поездок (действуют ограничения по срокам пребывания). Самое массовое пляжное направление: Средиземноморская и Эгейская ривьеры с отелями «всё включено», а также Стамбул и Каппадокия. Прямые рейсы из Минска в Стамбул и Анталью."),
    dict(iso_code="EG", name="Египет", visa_regime="on_arrival", currency_code="EGP",
         description="Туристическая виза оформляется по прилёте в аэропорту (платно); для отдыха только в курортах юга Синая достаточно бесплатного синайского штампа. Тёплое Красное море круглый год, коралловые рифы и памятники Древнего Египта. Прямые чартеры из Минска в Хургаду и Шарм-эль-Шейх."),
    dict(iso_code="AE", name="Объединённые Арабские Эмираты", visa_regime="none", currency_code="AED",
         description="Для граждан Беларуси действует безвизовый въезд для краткосрочных поездок. Пляжи Персидского залива, небоскрёбы Дубая и Абу-Даби, тематические парки и пустынные сафари; очень высокий уровень безопасности. Комфортный сезон — с октября по апрель, летом жара выше 40 °C."),
    dict(iso_code="ME", name="Черногория", visa_regime="none", currency_code="EUR",
         description="Граждане Беларуси могут находиться без визы до 30 дней. Небольшая балканская страна с Адриатическим побережьем, Боко-Которским заливом и горными национальными парками. Валюта — евро; прямых рейсов из Минска нет, обычно летят через Стамбул."),
    dict(iso_code="IT", name="Италия", visa_regime="required", currency_code="EUR",
         description="Страна Шенгенской зоны: гражданам Беларуси нужна шенгенская виза, оформляемая заранее через визовый центр. Рим, Флоренция, Венеция и Неаполь — одна из богатейших культурных программ мира и великая кухня. Прямых рейсов нет, путь — через Стамбул или аэропорты соседних стран."),
    dict(iso_code="ES", name="Испания", visa_regime="required", currency_code="EUR",
         description="Страна Шенгенской зоны: требуется шенгенская виза. Средиземноморские и канарские пляжи, архитектура Гауди, музеи Мадрида и андалусские города. Перелёт с пересадкой занимает 9–13 часов."),
]

STAR_F = {2: 0.55, 3: 1.0, 4: 1.6, 5: 2.7}
TYPE_F = dict(luxury=1.15, boutique=1.1, resort=1.1, family=1.05, apart=0.95, guesthouse=0.85,
              budget=0.9, business=1.0, spa=1.1, cave=1.15, mountain=1.0, city=1.0)
RATING_BASE = {2: 7.6, 3: 8.0, 4: 8.5, 5: 9.0}

TEXTS = {
    "budget": ["Недорогая гостиница с компактными номерами — вариант для тех, кто большую часть дня проводит на прогулках и экскурсиях.",
               "Простой отель эконом-класса: чистые номера и всё необходимое для ночёвки без лишних услуг."],
    "city": ["Отель среднего класса с удобными номерами и завтраком «шведский стол».",
             "Современный городской отель с просторными номерами и круглосуточной стойкой регистрации."],
    "boutique": ["Небольшой бутик-отель в отреставрированном здании с номерами в авторском дизайне.",
                 "Камерный отель на два десятка номеров с внимательным персоналом и атмосферой частного дома."],
    "apart": ["Апарт-отель со студиями и кухней в номере — удобно для семей и длительного проживания.",
              "Апартаменты с одной-двумя спальнями и оборудованной кухней, подходят для компании или семьи."],
    "business": ["Деловой отель с конференц-залами, тренажёрным залом и быстрым Wi‑Fi.",
                 "Отель для деловых поездок: тихие номера с рабочей зоной и ресторан на первом этаже."],
    "resort_beach": ["Курортный отель на первой линии со своим пляжем, бассейнами и вечерней анимацией.",
                     "Пляжный комплекс с несколькими бассейнами, ресторанами и детским клубом."],
    "resort_land": ["Курортный отель с бассейном, СПА и большой ухоженной территорией.",
                    "Загородный отель для спокойного отдыха: бассейн, СПА и ресторан местной кухни."],
    "family": ["Семейный отель с детским клубом, детским бассейном и семейными номерами.",
               "Отель ориентирован на отдых с детьми: анимация, детское меню и игровая площадка."],
    "luxury": ["Отель класса люкс с ресторанами, СПА и персональным обслуживанием.",
               "Пятизвёздочный отель с просторными номерами, бассейном и панорамными видами."],
    "guesthouse": ["Гостевой дом, который держит местная семья: домашние завтраки и советы хозяев.",
                   "Небольшой семейный гостевой дом с несколькими номерами и уютным двором."],
    "spa": ["Отель с большим СПА-центром, бассейном и оздоровительными программами.",
            "Спокойный отель для восстановления сил: термальная зона, массаж и бассейн."],
    "cave": ["Пещерный отель с номерами, вырубленными в туфовой скале, и террасой для наблюдения за шарами на рассвете.",
             "Отель в старом каменном доме с пещерными номерами и видом на долины."],
    "mountain": ["Горный отель с видом на хребты, камином в лобби и рестораном местной кухни.",
                 "Небольшой отель в горах: тёплые номера, сауна и помощь в организации походов."],
}


def hav(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def make_hotel(c, h):
    name, stars, typ, anchor = h
    rng = random.Random(zlib.crc32((c["key"] + name).encode("utf-8")))
    beach_city = c["sea"] is not None and c["scores"][0] >= 5
    allinc = c["country"] in ("TR", "EG") and beach_city
    if anchor >= 0:
        a = c["attr"][anchor]
        alat, alon, acat, aname = a[2], a[3], a[1], a[0]
        jit = 0.0008 if acat == "beach" else 0.0025
    else:
        alat, alon, acat, aname = c["lat"], c["lon"], None, None
        jit = 0.004
    lat = round(alat + rng.uniform(-jit, jit), 6)
    lon = round(alon + rng.uniform(-jit, jit), 6)
    dist = max(0.1, round(hav(c["lat"], c["lon"], lat, lon), 1))

    am = {"wifi"}
    chance = lambda p: rng.random() < p  # noqa: E731
    if typ == "budget":
        if chance(0.5): am.add("breakfast")
    elif typ == "city":
        am.add("breakfast")
        if chance(0.5): am.add("parking")
    elif typ == "boutique":
        am.add("breakfast")
        if stars >= 4 and chance(0.4): am.add("spa")
    elif typ == "apart":
        am |= {"kitchen", "family_rooms"}
        if chance(0.5): am.add("parking")
    elif typ == "business":
        am |= {"breakfast", "gym", "parking"}
        if chance(0.5): am.add("airport_shuttle")
    elif typ == "resort":
        am |= {"breakfast", "pool", "family_rooms", "parking"}
        if beach_city: am.add("beach_access")
        if stars >= 4: am.add("spa")
        if stars >= 5: am.add("gym")
        if allinc or chance(0.5): am.add("airport_shuttle")
    elif typ == "family":
        am |= {"breakfast", "pool", "family_rooms", "parking"}
        if beach_city: am.add("beach_access")
        if allinc or chance(0.5): am.add("airport_shuttle")
    elif typ == "luxury":
        am |= {"breakfast", "pool", "spa", "gym", "airport_shuttle", "parking"}
        if beach_city and (acat == "beach" or chance(0.6)): am.add("beach_access")
    elif typ == "guesthouse":
        am.add("breakfast")
        if chance(0.6): am.add("parking")
        if chance(0.3): am.add("kitchen")
    elif typ == "spa":
        am |= {"breakfast", "spa", "pool", "gym", "parking"}
    elif typ == "cave":
        am.add("breakfast")
        if stars >= 5: am |= {"spa", "pool"}
        if chance(0.7): am.add("airport_shuttle")
        if chance(0.5): am.add("parking")
    elif typ == "mountain":
        am |= {"breakfast", "parking"}
        if chance(0.6): am.add("family_rooms")
        if stars >= 4 and chance(0.6): am.add("spa")
    if acat == "beach" and beach_city and chance(0.5):
        am.add("beach_access")

    tkey = typ
    if typ == "resort":
        tkey = "resort_beach" if beach_city else "resort_land"
    text = rng.choice(TEXTS[tkey])
    if typ in ("resort", "family") and allinc:
        text += " Работает по системе «всё включено»."
    if aname:
        text += f" До центра — {str(dist).replace('.', ',')} км, рядом — {aname}."
    else:
        text += f" Расположен в центральной части города, до центра — {str(dist).replace('.', ',')} км."

    tf = TYPE_F[typ] * (1.25 if allinc and typ in ("resort", "family") else 1.0)
    price = c["hotel_base"] * STAR_F[stars] * tf * rng.uniform(0.9, 1.12)
    price = max(15, int(round(price / 5.0)) * 5)
    rating = round(min(9.8, RATING_BASE[stars] + rng.uniform(-0.5, 0.5)), 1)

    order = ["wifi", "breakfast", "pool", "parking", "beach_access", "spa", "gym",
             "family_rooms", "airport_shuttle", "kitchen"]
    return dict(city_key=c["key"], name=name, stars=stars, rating=rating,
                price_per_night_byn=byn(price), distance_center_km=dist,
                latitude=lat, longitude=lon, description=text,
                amenities=[x for x in order if x in am])


def main():
    cities_src = data_a.CITIES + data_b.CITIES + data_c.CITIES
    cities, climate, hotels, attractions = [], [], [], []
    keys = ["beach", "culture", "nature", "gastronomy", "nightlife", "safety", "family_friendly"]
    for c in cities_src:
        cities.append(dict(key=c["key"], country_iso=c["country"], name=c["name"],
                           latitude=c["lat"], longitude=c["lon"], description=c["desc"],
                           avg_daily_cost_byn=byn(c["daily"]), flight_price_byn=byn(c["flight"]),
                           flight_hours=float(c["hours"]),
                           scores={k: float(v) for k, v in zip(keys, c["scores"])}))
        for m in range(12):
            climate.append(dict(city_key=c["key"], month=m + 1, avg_temp_c=float(c["temp"][m]),
                                precipitation_mm=float(c["prec"][m]),
                                sea_temp_c=None if c["sea"] is None else float(c["sea"][m])))
        for h in c["hotels"]:
            hotels.append(make_hotel(c, h))
        for a in c["attr"]:
            name, cat, lat, lon, dur, price, pop, hours, desc = a
            attractions.append(dict(city_key=c["key"], name=name, category=cat, description=desc,
                                    latitude=lat, longitude=lon, visit_duration_min=dur,
                                    price_byn=byn(price), popularity=pop, opening_hours=hours))
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, data in [("countries.json", COUNTRIES), ("cities.json", cities), ("climate.json", climate),
                        ("hotels.json", hotels), ("attractions.json", attractions)]:
        (OUT / fname).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(COUNTRIES), len(cities), len(climate), len(hotels), len(attractions))


if __name__ == "__main__":
    main()
