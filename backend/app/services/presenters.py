"""Преобразование моделей БД в схемы ответов API."""

from app.models import Attraction, City, Country, Hotel
from app.schemas.catalog import (
    AttractionKB,
    AttractionOut,
    CityDetail,
    CityDetailKB,
    CityShort,
    CityShortKB,
    ClimateMonth,
    CountryInCity,
    CountryKB,
    CountryOut,
    CountryShort,
    HotelKB,
    HotelOut,
    ScoreOut,
)
from app.schemas.common import CityRef, CodeName, CountryRef
from app.services.formatting import short_text
from app.shared_data import visa_regime_labels


def _f(value) -> float | None:
    return None if value is None else float(value)


def country_ref(country: Country) -> CountryRef:
    return CountryRef(id=country.id, name=country.name)


def city_ref(city: City) -> CityRef:
    return CityRef(id=city.id, name=city.name, country=country_ref(city.country))


def city_short(city: City) -> CityShort:
    return CityShort(
        id=city.id,
        name=city.name,
        country=country_ref(city.country),
        description_short=short_text(city.description),
        avg_daily_cost_usd=float(city.avg_daily_cost_usd),
        flight_hours=float(city.flight_hours),
        latitude=float(city.latitude),
        longitude=float(city.longitude),
    )


def city_short_kb(city: City) -> CityShortKB:
    return CityShortKB(**city_short(city).model_dump(), is_archived=city.is_archived)


def country_short(country: Country, cities_count: int) -> CountryShort:
    return CountryShort(
        id=country.id,
        name=country.name,
        iso_code=country.iso_code,
        visa_regime=country.visa_regime,
        visa_regime_label=visa_regime_labels().get(country.visa_regime, country.visa_regime),
        cities_count=cities_count,
    )


def country_out(country: Country, include_archived: bool = False) -> CountryOut:
    cities = [c for c in country.cities if include_archived or not c.is_archived]
    return CountryOut(
        **country_short(country, len(cities)).model_dump(),
        currency_code=country.currency_code,
        description=country.description,
        cities=[city_short(c) for c in cities],
    )


def country_kb(country: Country) -> CountryKB:
    return CountryKB(**country_out(country, include_archived=True).model_dump(), is_archived=country.is_archived)


def hotel_out(hotel: Hotel) -> HotelOut:
    return HotelOut(
        id=hotel.id,
        city_id=hotel.city_id,
        name=hotel.name,
        stars=hotel.stars,
        rating=float(hotel.rating),
        price_per_night_usd=float(hotel.price_per_night_usd),
        distance_center_km=float(hotel.distance_center_km),
        latitude=_f(hotel.latitude),
        longitude=_f(hotel.longitude),
        description=hotel.description,
        is_demo=hotel.is_demo,
        amenities=[CodeName(code=a.code, name=a.name) for a in hotel.amenities],
    )


def hotel_kb(hotel: Hotel) -> HotelKB:
    return HotelKB(**hotel_out(hotel).model_dump(), is_archived=hotel.is_archived)


def attraction_out(attraction: Attraction) -> AttractionOut:
    return AttractionOut(
        id=attraction.id,
        city_id=attraction.city_id,
        name=attraction.name,
        description=attraction.description,
        category=CodeName(code=attraction.category.code, name=attraction.category.name),
        latitude=_f(attraction.latitude),
        longitude=_f(attraction.longitude),
        visit_duration_min=attraction.visit_duration_min,
        price_usd=float(attraction.price_usd),
        popularity=attraction.popularity,
        opening_hours=attraction.opening_hours,
    )


def attraction_kb(attraction: Attraction) -> AttractionKB:
    return AttractionKB(**attraction_out(attraction).model_dump(), is_archived=attraction.is_archived)


def _detail_fields(city: City) -> dict:
    country = city.country
    scores = sorted(city.scores, key=lambda s: s.criterion.sort_order)
    return {
        "id": city.id,
        "name": city.name,
        "country": CountryInCity(
            id=country.id,
            name=country.name,
            visa_regime=country.visa_regime,
            visa_regime_label=visa_regime_labels().get(country.visa_regime, country.visa_regime),
        ),
        "latitude": float(city.latitude),
        "longitude": float(city.longitude),
        "description": city.description,
        "avg_daily_cost_usd": float(city.avg_daily_cost_usd),
        "flight_price_usd": float(city.flight_price_usd),
        "flight_hours": float(city.flight_hours),
        "climate": [
            ClimateMonth(
                month=c.month,
                avg_temp_c=float(c.avg_temp_c),
                precipitation_mm=float(c.precipitation_mm),
                sea_temp_c=_f(c.sea_temp_c),
            )
            for c in city.climate
        ],
        "scores": [
            ScoreOut(criterion_code=s.criterion.code, criterion_name=s.criterion.name, value=float(s.value))
            for s in scores
            if s.criterion.is_active
        ],
    }


def city_detail(city: City) -> CityDetail:
    return CityDetail(
        **_detail_fields(city),
        hotels=[hotel_out(h) for h in city.hotels if not h.is_archived],
        attractions=[attraction_out(a) for a in city.attractions if not a.is_archived],
    )


def city_detail_kb(city: City) -> CityDetailKB:
    return CityDetailKB(
        **_detail_fields(city),
        is_archived=city.is_archived,
        hotels=[hotel_kb(h) for h in city.hotels],
        attractions=[attraction_kb(a) for a in city.attractions],
    )
