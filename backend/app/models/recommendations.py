"""Запуски подбора, их результаты и сохранённые подборки."""

from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, IdPk


class RecommendationRun(Base):
    """Один запуск подбора уровня 1 (направления)."""

    __tablename__ = "recommendation_runs"

    id: Mapped[IdPk]
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("preference_profiles.id", ondelete="SET NULL")
    )
    method: Mapped[str] = mapped_column(Text)
    edition: Mapped[str] = mapped_column(Text)
    # Профиль на момент запуска (журнал для воспроизводимости); текст интересов — зашифрован.
    profile_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Предупреждения запуска (деградация ИИ и т. п.) — для точного повтора ответа.
    warnings: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"), default=list)
    created_at: Mapped[CreatedAt]

    exclusions: Mapped[list["RunExclusion"]] = relationship(cascade="all, delete-orphan")
    results: Mapped[list["RunResult"]] = relationship(cascade="all, delete-orphan", order_by="RunResult.rank")


class RunExclusion(Base):
    __tablename__ = "run_exclusions"

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), primary_key=True)
    reason_code: Mapped[str] = mapped_column(Text)
    reason_text: Mapped[str] = mapped_column(Text)


class RunResult(Base):
    __tablename__ = "run_results"

    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recommendation_runs.id", ondelete="CASCADE"), primary_key=True
    )
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    score: Mapped[Decimal] = mapped_column(Numeric(6, 4))

    criteria: Mapped[list["RunResultCriterion"]] = relationship(cascade="all, delete-orphan")


class RunResultCriterion(Base):
    """Значение, нормализованное значение, вес и вклад критерия для города в запуске."""

    __tablename__ = "run_result_criteria"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "city_id"],
            ["run_results.run_id", "run_results.city_id"],
            ondelete="CASCADE",
            name="fk_run_result_criteria_run_results",
        ),
    )

    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    city_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    criterion_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criteria.id"), primary_key=True)
    raw_value: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    normalized_value: Mapped[Decimal] = mapped_column(Numeric(8, 6))
    weight: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    contribution: Mapped[Decimal] = mapped_column(Numeric(8, 6))


class Selection(Base):
    """Подборка: город + отель + достопримечательности + период."""

    __tablename__ = "selections"

    id: Mapped[IdPk]
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("recommendation_runs.id", ondelete="SET NULL"))
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"))
    hotel_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("hotels.id"))
    title: Mapped[str] = mapped_column(Text)
    # Условия на момент сохранения (историческое значение).
    month: Mapped[int] = mapped_column(SmallInteger)
    nights: Mapped[int] = mapped_column(SmallInteger)
    travelers: Mapped[int] = mapped_column(SmallInteger)
    city_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    hotel_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    explanation: Mapped[str] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    attractions: Mapped[list["SelectionAttraction"]] = relationship(
        cascade="all, delete-orphan", order_by="SelectionAttraction.position"
    )


class SelectionAttraction(Base):
    __tablename__ = "selection_attractions"

    selection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("selections.id", ondelete="CASCADE"), primary_key=True
    )
    attraction_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("attractions.id"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger)
    match_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
