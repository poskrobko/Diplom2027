"""Схемы каталога (просмотр справочника) и справочных данных."""

from typing import Literal

from app.schemas.common import ApiModel, CodeName, CountryRef

VisaRegime = Literal["none", "on_arrival", "evisa", "required"]


class CriterionOut(ApiModel):
    code: str
    name: str
    description: str
    level: Literal["city", "hotel"]
    direction: Literal["max", "min"]
    value_source: Literal["expert", "computed", "catalog", "ai"]


class CriterionAdminOut(CriterionOut):
    id: int
    sort_order: int
    is_active: bool


class CityShort(ApiModel):
    id: int
    name: str
    country: CountryRef
    description_short: str
    avg_daily_cost_usd: float
    flight_hours: float
    # Координаты для карты каталога (catalog_map); поля добавлены в обеих редакциях.
    latitude: float
    longitude: float


class CityShortKB(CityShort):
    is_archived: bool


class CountryShort(ApiModel):
    id: int
    name: str
    iso_code: str
    visa_regime: VisaRegime
    visa_regime_label: str
    cities_count: int


class CountryOut(CountryShort):
    currency_code: str
    description: str
    cities: list[CityShort]


class CountryKB(CountryOut):
    is_archived: bool


class CountryInCity(ApiModel):
    id: int
    name: str
    visa_regime: VisaRegime
    visa_regime_label: str


class ClimateMonth(ApiModel):
    month: int
    avg_temp_c: float
    precipitation_mm: float
    sea_temp_c: float | None


class ScoreOut(ApiModel):
    criterion_code: str
    criterion_name: str
    value: float


class HotelOut(ApiModel):
    id: int
    city_id: int
    name: str
    stars: int
    rating: float
    price_per_night_usd: float
    distance_center_km: float
    latitude: float | None
    longitude: float | None
    description: str
    is_demo: bool
    amenities: list[CodeName]


class HotelKB(HotelOut):
    is_archived: bool


class AttractionOut(ApiModel):
    id: int
    city_id: int
    name: str
    description: str
    category: CodeName
    latitude: float | None
    longitude: float | None
    visit_duration_min: int
    price_usd: float
    popularity: int
    opening_hours: str | None


class AttractionKB(AttractionOut):
    is_archived: bool


class CityDetail(ApiModel):
    id: int
    name: str
    country: CountryInCity
    latitude: float
    longitude: float
    description: str
    avg_daily_cost_usd: float
    flight_price_usd: float
    flight_hours: float
    climate: list[ClimateMonth]
    scores: list[ScoreOut]
    hotels: list[HotelOut]
    attractions: list[AttractionOut]


class CityDetailKB(CityDetail):
    """Карточка города для эксперта: с архивными отелями и достопримечательностями."""

    is_archived: bool
    hotels: list[HotelKB]  # type: ignore[assignment]
    attractions: list[AttractionKB]  # type: ignore[assignment]
