"""Таблицы дипломной редакции (ветка миграций `diploma`, контракт 08 §11).

Используются только при включённых флагах соответствующих функций: в схеме курсовой этих таблиц нет.
Поэтому они описаны в отдельных метаданных `diploma_metadata` (копия базовых таблиц + дипломные),
а Base.metadata по-прежнему в точности соответствует схеме курсовой. Колонка
`preference_profiles.weight_mode` не отображена в модели PreferenceProfile (иначе курсовая перестала бы
работать на своей схеме) — к ней обращаются через таблицу `profile_weight_mode`.
"""

from datetime import datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.models.base import NAMING_CONVENTION, Base, CreatedAt, IdPk

# Метаданные дипломной схемы: копии таблиц курсовой (для внешних ключей) + таблицы ветки diploma.
diploma_metadata = MetaData(naming_convention=NAMING_CONVENTION)
for _table in Base.metadata.sorted_tables:
    _table.to_metadata(diploma_metadata)

profile_weight_mode = diploma_metadata.tables["preference_profiles"]
profile_weight_mode.append_column(Column("weight_mode", Text, server_default=text("'direct'"), nullable=False))
profile_weight_mode.append_constraint(CheckConstraint("weight_mode IN ('direct', 'ahp')", name="weight_mode"))


class DiplomaBase(DeclarativeBase):
    metadata = diploma_metadata


AHP_MATRIX_CODES = ("groups", "cost", "climate", "impressions", "comfort", "hotel")
VERSION_REASONS = ("create", "edit", "learning", "restore")
METHOD_CODES = ("topsis", "saw", "vikor")
IMPORT_ENTITIES = ("cities", "hotels", "attractions", "climate")
IMPORT_STATUSES = ("validated", "imported", "failed")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _profile_fk() -> ForeignKey:
    return ForeignKey("preference_profiles.id", ondelete="CASCADE")


def _run_fk() -> ForeignKey:
    return ForeignKey("recommendation_runs.id", ondelete="CASCADE")


# --- МАИ ---


class ProfileAhpComparison(DiplomaBase):
    """Элемент верхнего треугольника матрицы попарных сравнений (шкала Саати)."""

    __tablename__ = "profile_ahp_comparisons"
    __table_args__ = (
        CheckConstraint(f"matrix_code IN ({_in(AHP_MATRIX_CODES)})", name="matrix_code"),
        # 1/9 при numeric(8,5) хранится как 0.11111.
        CheckConstraint("value BETWEEN 0.11111 AND 9", name="value_range"),
    )

    profile_id: Mapped[int] = mapped_column(BigInteger, _profile_fk(), primary_key=True)
    matrix_code: Mapped[str] = mapped_column(Text, primary_key=True)
    row_code: Mapped[str] = mapped_column(Text, primary_key=True)
    col_code: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Decimal] = mapped_column(Numeric(8, 5))


class ProfileAhpResult(DiplomaBase):
    """Локальный вес элемента матрицы (для группы — вес группы)."""

    __tablename__ = "profile_ahp_results"
    __table_args__ = (
        CheckConstraint(f"matrix_code IN ({_in(AHP_MATRIX_CODES)})", name="matrix_code"),
        CheckConstraint("weight BETWEEN 0 AND 1", name="weight_range"),
    )

    profile_id: Mapped[int] = mapped_column(BigInteger, _profile_fk(), primary_key=True)
    matrix_code: Mapped[str] = mapped_column(Text, primary_key=True)
    item_code: Mapped[str] = mapped_column(Text, primary_key=True)
    weight: Mapped[Decimal] = mapped_column(Numeric(8, 6))


class ProfileAhpStatus(DiplomaBase):
    """Итог согласованности МАИ по профилю; `matrices` — λmax, CI, CR и подсказка по каждой матрице."""

    __tablename__ = "profile_ahp_status"

    profile_id: Mapped[int] = mapped_column(BigInteger, _profile_fk(), primary_key=True)
    cr_max: Mapped[Decimal] = mapped_column(Numeric(6, 4))
    consistent: Mapped[bool] = mapped_column(Boolean)
    matrices: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


# --- версии профиля ---


class ProfileVersion(DiplomaBase):
    __tablename__ = "profile_versions"
    __table_args__ = (
        UniqueConstraint("profile_id", "version_no"),
        CheckConstraint(f"reason IN ({_in(VERSION_REASONS)})", name="reason"),
        CheckConstraint("version_no > 0", name="version_no_positive"),
    )

    id: Mapped[IdPk]
    profile_id: Mapped[int] = mapped_column(BigInteger, _profile_fk())
    version_no: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    # ProfileInput на момент изменения; текст интересов — зашифрован (interests_text_enc).
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]


# --- результаты методов подбора ---


class RunMethodResult(DiplomaBase):
    __tablename__ = "run_method_results"
    __table_args__ = (CheckConstraint(f"method IN ({_in(METHOD_CODES)})", name="method"),)

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    method: Mapped[str] = mapped_column(Text, primary_key=True)
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    score: Mapped[Decimal] = mapped_column(Numeric(6, 4))


class RunMethodCriterion(DiplomaBase):
    __tablename__ = "run_method_criteria"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "method", "city_id"],
            ["run_method_results.run_id", "run_method_results.method", "run_method_results.city_id"],
            ondelete="CASCADE",
            name="fk_run_method_criteria_run_method_results",
        ),
    )

    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    method: Mapped[str] = mapped_column(Text, primary_key=True)
    city_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    criterion_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criteria.id"), primary_key=True)
    normalized_value: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    contribution: Mapped[Decimal] = mapped_column(Numeric(8, 6))


class RunConsensus(DiplomaBase):
    """Сводный рейтинг (метод Борда); ранги по методам — в run_method_results."""

    __tablename__ = "run_consensus"

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    borda: Mapped[int] = mapped_column(SmallInteger)


class RunAgreement(DiplomaBase):
    __tablename__ = "run_agreement"
    __table_args__ = (CheckConstraint("kendall_w BETWEEN 0 AND 1", name="kendall_w_range"),)

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    same_leader: Mapped[bool] = mapped_column(Boolean)
    kendall_w: Mapped[Decimal] = mapped_column(Numeric(5, 4))
    vikor_c1: Mapped[bool | None] = mapped_column(Boolean)
    vikor_c2: Mapped[bool | None] = mapped_column(Boolean)


class RunMatrix(DiplomaBase):
    """Снимок критериев и альтернатив запуска (журнал для what-if и чувствительности)."""

    __tablename__ = "run_matrix"

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    matrix: Mapped[dict[str, Any]] = mapped_column(JSONB)


class RunSensitivity(DiplomaBase):
    __tablename__ = "run_sensitivity"
    __table_args__ = (CheckConstraint(f"method IN ({_in(METHOD_CODES)})", name="method"),)

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    method: Mapped[str] = mapped_column(Text, primary_key=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]


class RunExplanation(DiplomaBase):
    __tablename__ = "run_explanations"
    __table_args__ = (CheckConstraint("mode IN ('llm', 'template')", name="mode"),)

    run_id: Mapped[int] = mapped_column(BigInteger, _run_fk(), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


# --- оценки и маршруты подборок ---


class SelectionRating(DiplomaBase):
    __tablename__ = "selection_ratings"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)

    selection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("selections.id", ondelete="CASCADE"), primary_key=True
    )
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class SelectionRatingCriterion(DiplomaBase):
    __tablename__ = "selection_rating_criteria"
    __table_args__ = (CheckConstraint("sentiment IN ('liked', 'disliked')", name="sentiment"),)

    selection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("selection_ratings.selection_id", ondelete="CASCADE"), primary_key=True
    )
    criterion_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criteria.id"), primary_key=True)
    sentiment: Mapped[str] = mapped_column(Text)


class SelectionRouteItem(DiplomaBase):
    __tablename__ = "selection_route_items"
    __table_args__ = (
        CheckConstraint("day_no BETWEEN 1 AND 14", name="day_no_range"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("travel_min >= 0", name="travel_nonnegative"),
        CheckConstraint("depart_time >= arrive_time", name="depart_after_arrive"),
    )

    selection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("selections.id", ondelete="CASCADE"), primary_key=True
    )
    day_no: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    attraction_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("attractions.id"))
    arrive_time: Mapped[time] = mapped_column(Time)
    depart_time: Mapped[time] = mapped_column(Time)
    travel_min: Mapped[int] = mapped_column(SmallInteger)


# --- импорт справочника ---


class KbImportJob(DiplomaBase):
    __tablename__ = "kb_import_jobs"
    __table_args__ = (
        CheckConstraint(f"entity IN ({_in(IMPORT_ENTITIES)})", name="entity"),
        CheckConstraint(f"status IN ({_in(IMPORT_STATUSES)})", name="status"),
        CheckConstraint("total >= 0 AND created >= 0 AND updated >= 0 AND skipped >= 0", name="counters"),
    )

    id: Mapped[IdPk]
    entity: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    total: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    # Провалидированные строки до commit (после commit — журнал импорта).
    payload: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[CreatedAt]
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KbImportError(DiplomaBase):
    __tablename__ = "kb_import_errors"

    job_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("kb_import_jobs.id", ondelete="CASCADE"), primary_key=True
    )
    row_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    field: Mapped[str] = mapped_column(Text, primary_key=True)
    message: Mapped[str] = mapped_column(Text)
