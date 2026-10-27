"""Модели данных (SQLAlchemy 2, типизированные). Схема — docs/contracts/02-db-schema.md."""

from app.models.base import Base
from app.models.catalog import (
    Amenity,
    Attraction,
    AttractionCategory,
    AttractionEmbedding,
    City,
    CityClimate,
    CityScore,
    Country,
    Criterion,
    Hotel,
    HotelAmenity,
)
from app.models.profiles import (
    PreferenceProfile,
    ProfileAmenity,
    ProfileExcludedCountry,
    ProfileInterestCategory,
    ProfileWeight,
)
from app.models.recommendations import (
    RecommendationRun,
    RunExclusion,
    RunResult,
    RunResultCriterion,
    Selection,
    SelectionAttraction,
)
from app.models.service import AICallLog, Backup
from app.models.users import ROLES, RefreshToken, User

__all__ = [
    "ROLES",
    "AICallLog",
    "Amenity",
    "Attraction",
    "AttractionCategory",
    "AttractionEmbedding",
    "Backup",
    "Base",
    "City",
    "CityClimate",
    "CityScore",
    "Country",
    "Criterion",
    "Hotel",
    "HotelAmenity",
    "PreferenceProfile",
    "ProfileAmenity",
    "ProfileExcludedCountry",
    "ProfileInterestCategory",
    "ProfileWeight",
    "RecommendationRun",
    "RefreshToken",
    "RunExclusion",
    "RunResult",
    "RunResultCriterion",
    "Selection",
    "SelectionAttraction",
    "User",
]
