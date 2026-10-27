"""Профили предпочтений туристов."""

from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    LargeBinary,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IdPk, UpdatedAt


class PreferenceProfile(Base):
    __tablename__ = "preference_profiles"
    __table_args__ = (
        CheckConstraint("source IN ('form', 'text')", name="source"),
        CheckConstraint("month BETWEEN 1 AND 12", name="month_range"),
        CheckConstraint("nights BETWEEN 1 AND 30", name="nights_range"),
        CheckConstraint("adults BETWEEN 1 AND 10", name="adults_range"),
        CheckConstraint("children BETWEEN 0 AND 10", name="children_range"),
        CheckConstraint("budget_usd IS NULL OR budget_usd BETWEEN 100 AND 100000", name="budget_range"),
        CheckConstraint("max_flight_hours IS NULL OR max_flight_hours BETWEEN 1 AND 24", name="max_flight_hours_range"),
        CheckConstraint(
            "preferred_climate IS NULL OR preferred_climate IN ('hot', 'warm', 'mild', 'cool')",
            name="preferred_climate",
        ),
        CheckConstraint("min_stars IS NULL OR min_stars BETWEEN 1 AND 5", name="min_stars_range"),
    )

    id: Mapped[IdPk]
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, server_default=text("'form'"), default="form")
    month: Mapped[int] = mapped_column(SmallInteger)
    nights: Mapped[int] = mapped_column(SmallInteger)
    adults: Mapped[int] = mapped_column(SmallInteger)
    children: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"), default=0)
    budget_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    visa_free_only: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    max_flight_hours: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    preferred_climate: Mapped[str | None] = mapped_column(Text)
    interests_text_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # AES-256-GCM
    min_stars: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    weights: Mapped[list["ProfileWeight"]] = relationship(cascade="all, delete-orphan")
    interest_categories: Mapped[list["ProfileInterestCategory"]] = relationship(cascade="all, delete-orphan")
    amenities: Mapped[list["ProfileAmenity"]] = relationship(cascade="all, delete-orphan")
    excluded_countries: Mapped[list["ProfileExcludedCountry"]] = relationship(cascade="all, delete-orphan")


class ProfileWeight(Base):
    """Важность критерия (города или отеля) для профиля, 0–5."""

    __tablename__ = "profile_weights"
    __table_args__ = (CheckConstraint("weight BETWEEN 0 AND 5", name="weight_range"),)

    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    criterion_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criteria.id"), primary_key=True)
    weight: Mapped[int] = mapped_column(SmallInteger)


class ProfileInterestCategory(Base):
    __tablename__ = "profile_interest_categories"

    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("attraction_categories.id"), primary_key=True)


class ProfileAmenity(Base):
    __tablename__ = "profile_amenities"

    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    amenity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("amenities.id"), primary_key=True)


class ProfileExcludedCountry(Base):
    __tablename__ = "profile_excluded_countries"

    profile_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    country_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("countries.id"), primary_key=True)
