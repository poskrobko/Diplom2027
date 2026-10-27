"""Справочники (база знаний): страны, города, климат, критерии, отели, достопримечательности."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IdPk, UpdatedAt


class Country(Base):
    __tablename__ = "countries"
    __table_args__ = (
        CheckConstraint("visa_regime IN ('none', 'on_arrival', 'evisa', 'required')", name="visa_regime"),
    )

    id: Mapped[IdPk]
    name: Mapped[str] = mapped_column(Text, unique=True)
    iso_code: Mapped[str] = mapped_column(String(2), unique=True)
    visa_regime: Mapped[str] = mapped_column(Text)
    currency_code: Mapped[str] = mapped_column(String(3))
    description: Mapped[str] = mapped_column(Text, server_default=text("''"), default="")
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    cities: Mapped[list["City"]] = relationship(back_populates="country", order_by="City.name")


class City(Base):
    __tablename__ = "cities"
    __table_args__ = (
        UniqueConstraint("country_id", "name"),
        CheckConstraint("avg_daily_cost_usd > 0", name="avg_daily_cost_positive"),
        CheckConstraint("flight_price_usd >= 0", name="flight_price_nonnegative"),
        CheckConstraint("flight_hours > 0", name="flight_hours_positive"),
    )

    id: Mapped[IdPk]
    country_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("countries.id"), index=True)
    name: Mapped[str] = mapped_column(Text)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    description: Mapped[str] = mapped_column(Text, server_default=text("''"), default="")
    # Питание, транспорт, развлечения на 1 взрослого в день.
    avg_daily_cost_usd: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    # Перелёт туда-обратно из Минска на 1 взрослого.
    flight_price_usd: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    # Время перелёта в одну сторону с учётом пересадок.
    flight_hours: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    country: Mapped[Country] = relationship(back_populates="cities")
    climate: Mapped[list["CityClimate"]] = relationship(cascade="all, delete-orphan", order_by="CityClimate.month")
    scores: Mapped[list["CityScore"]] = relationship(cascade="all, delete-orphan")
    hotels: Mapped[list["Hotel"]] = relationship(back_populates="city", order_by="Hotel.id")
    attractions: Mapped[list["Attraction"]] = relationship(back_populates="city", order_by="Attraction.id")


class CityClimate(Base):
    __tablename__ = "city_climate"
    __table_args__ = (
        CheckConstraint("month BETWEEN 1 AND 12", name="month_range"),
        CheckConstraint("precipitation_mm >= 0", name="precipitation_nonnegative"),
    )

    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id", ondelete="CASCADE"), primary_key=True)
    month: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    avg_temp_c: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    precipitation_mm: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    sea_temp_c: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))


class Criterion(Base):
    __tablename__ = "criteria"
    __table_args__ = (
        CheckConstraint("level IN ('city', 'hotel')", name="level"),
        CheckConstraint("direction IN ('max', 'min')", name="direction"),
        CheckConstraint("value_source IN ('expert', 'computed', 'catalog', 'ai')", name="value_source"),
    )

    id: Mapped[IdPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text)
    direction: Mapped[str] = mapped_column(Text)
    value_source: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), default=True)


class CityScore(Base):
    """Экспертная оценка города по критерию (только value_source = 'expert' — проверяет сервис)."""

    __tablename__ = "city_scores"
    __table_args__ = (CheckConstraint("value BETWEEN 0 AND 10", name="value_range"),)

    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id", ondelete="CASCADE"), primary_key=True)
    criterion_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criteria.id"), primary_key=True)
    value: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    updated_at: Mapped[UpdatedAt]
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))

    criterion: Mapped[Criterion] = relationship(lazy="joined")


class Amenity(Base):
    __tablename__ = "amenities"

    id: Mapped[IdPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)


class Hotel(Base):
    __tablename__ = "hotels"
    __table_args__ = (
        UniqueConstraint("city_id", "name"),
        CheckConstraint("stars BETWEEN 1 AND 5", name="stars_range"),
        CheckConstraint("rating BETWEEN 0 AND 10", name="rating_range"),
        CheckConstraint("price_per_night_usd > 0", name="price_positive"),
        CheckConstraint("distance_center_km >= 0", name="distance_nonnegative"),
    )

    id: Mapped[IdPk]
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), index=True)
    name: Mapped[str] = mapped_column(Text)
    stars: Mapped[int] = mapped_column(SmallInteger)
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    price_per_night_usd: Mapped[Decimal] = mapped_column(Numeric(8, 2))  # за номер
    distance_center_km: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    description: Mapped[str] = mapped_column(Text, server_default=text("''"), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), default=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    city: Mapped[City] = relationship(back_populates="hotels")
    amenities: Mapped[list[Amenity]] = relationship(secondary="hotel_amenities", order_by="Amenity.id")


class HotelAmenity(Base):
    __tablename__ = "hotel_amenities"

    hotel_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("hotels.id", ondelete="CASCADE"), primary_key=True)
    amenity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("amenities.id"), primary_key=True)


class AttractionCategory(Base):
    __tablename__ = "attraction_categories"

    id: Mapped[IdPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)


class Attraction(Base):
    __tablename__ = "attractions"
    __table_args__ = (
        UniqueConstraint("city_id", "name"),
        CheckConstraint("visit_duration_min > 0", name="visit_duration_positive"),
        CheckConstraint("price_usd >= 0", name="price_nonnegative"),
        CheckConstraint("popularity BETWEEN 1 AND 10", name="popularity_range"),
    )

    id: Mapped[IdPk]
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), index=True)
    category_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("attraction_categories.id"))
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    visit_duration_min: Mapped[int] = mapped_column(SmallInteger)
    price_usd: Mapped[Decimal] = mapped_column(Numeric(7, 2), server_default=text("0"), default=0)
    popularity: Mapped[int] = mapped_column(SmallInteger, server_default=text("5"), default=5)
    opening_hours: Mapped[str | None] = mapped_column(Text)  # формат OSM, используется в дипломе
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    city: Mapped[City] = relationship(back_populates="attractions")
    category: Mapped[AttractionCategory] = relationship(lazy="joined")
    embedding: Mapped["AttractionEmbedding | None"] = relationship(viewonly=True)

    @property
    def embedding_text(self) -> str:
        """Текст, по которому строится вектор: «Название. Описание»."""
        return f"{self.name}. {self.description}"


class AttractionEmbedding(Base):
    __tablename__ = "attraction_embeddings"

    attraction_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("attractions.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(Text)
    dim: Mapped[int] = mapped_column(SmallInteger)
    vector: Mapped[list[float]] = mapped_column(ARRAY(REAL))
    source_hash: Mapped[str] = mapped_column(Text)  # SHA-256 текста — для обнаружения устаревших
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
