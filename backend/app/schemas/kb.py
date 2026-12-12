"""Входные схемы базы знаний (ведение справочника экспертом)."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.catalog import VisaRegime


class _Input(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class CountryInput(_Input):
    name: str = Field(min_length=1, max_length=100)
    iso_code: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    visa_regime: VisaRegime
    currency_code: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    description: str = Field("", max_length=5000)

    @field_validator("iso_code", "currency_code")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()


class CityInput(_Input):
    country_id: int
    name: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    description: str = Field("", max_length=5000)
    avg_daily_cost_byn: float = Field(gt=0, le=100000)
    flight_price_byn: float = Field(ge=0, le=100000)
    flight_hours: float = Field(gt=0, le=99)


class ClimateInput(_Input):
    month: int = Field(ge=1, le=12)
    avg_temp_c: float = Field(ge=-60, le=60)
    precipitation_mm: float = Field(ge=0, le=5000)
    sea_temp_c: float | None = Field(None, ge=-5, le=40)


class ScoreInput(_Input):
    criterion_code: str
    value: float = Field(ge=0, le=10)


class HotelInput(_Input):
    city_id: int
    name: str = Field(min_length=1, max_length=200)
    stars: int = Field(ge=1, le=5)
    rating: float = Field(ge=0, le=10)
    price_per_night_byn: float = Field(gt=0, le=100000)
    distance_center_km: float = Field(ge=0, le=999)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    description: str = Field("", max_length=5000)
    amenity_codes: list[str] = Field(default_factory=list)
    # Отели, введённые экспертом, по умолчанию считаются реальными (демо — только из seed).
    is_demo: bool = False


class AttractionInput(_Input):
    city_id: int
    category_code: str
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    visit_duration_min: int = Field(ge=1, le=1440)
    price_byn: float = Field(0, ge=0, le=100000)
    popularity: int = Field(5, ge=1, le=10)
    opening_hours: str | None = Field(None, max_length=500)


class EmbeddingsRebuildRequest(BaseModel):
    only_stale: bool = True


class EmbeddingsRebuildResult(BaseModel):
    processed: int
    skipped: int
    failed: int


class EmbeddingsStatus(BaseModel):
    total: int
    up_to_date: int
    stale: int
    missing: int
    model: str
