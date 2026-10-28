"""Таблицы дипломной редакции (контракт 08 §11).

МАИ (profile_ahp_*), версии профиля, результаты методов и сводный рейтинг, снимок матрицы,
кэш чувствительности и обоснований, оценки и маршруты подборок, журнал импорта справочника,
колонка preference_profiles.weight_mode. Применяется только при EDITION=diploma (`upgrade heads`).

Revision ID: dp0002
Revises: dp0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "dp0002"
down_revision: str | Sequence[str] | None = "dp0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AHP_CODES = "'groups', 'cost', 'climate', 'impressions', 'comfort', 'hotel'"
METHODS = "'topsis', 'saw', 'vikor'"


def _now() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def _fk_run(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["run_id"], ["recommendation_runs.id"], ondelete="CASCADE", name=f"fk_{table}_run_id_recommendation_runs"
    )


def upgrade() -> None:
    op.add_column(
        "preference_profiles",
        sa.Column("weight_mode", sa.Text(), server_default=sa.text("'direct'"), nullable=False),
    )
    op.create_check_constraint(
        "ck_preference_profiles_weight_mode", "preference_profiles", "weight_mode IN ('direct', 'ahp')"
    )

    op.create_table(
        "profile_ahp_comparisons",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("matrix_code", sa.Text(), nullable=False),
        sa.Column("row_code", sa.Text(), nullable=False),
        sa.Column("col_code", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(8, 5), nullable=False),
        sa.CheckConstraint(f"matrix_code IN ({AHP_CODES})", name="ck_profile_ahp_comparisons_matrix_code"),
        sa.CheckConstraint("value BETWEEN 0.11111 AND 9", name="ck_profile_ahp_comparisons_value_range"),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            ondelete="CASCADE",
            name="fk_profile_ahp_comparisons_profile_id_preference_profiles",
        ),
        sa.PrimaryKeyConstraint("profile_id", "matrix_code", "row_code", "col_code", name="pk_profile_ahp_comparisons"),
    )
    op.create_table(
        "profile_ahp_results",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("matrix_code", sa.Text(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("weight", sa.Numeric(8, 6), nullable=False),
        sa.CheckConstraint(f"matrix_code IN ({AHP_CODES})", name="ck_profile_ahp_results_matrix_code"),
        sa.CheckConstraint("weight BETWEEN 0 AND 1", name="ck_profile_ahp_results_weight_range"),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            ondelete="CASCADE",
            name="fk_profile_ahp_results_profile_id_preference_profiles",
        ),
        sa.PrimaryKeyConstraint("profile_id", "matrix_code", "item_code", name="pk_profile_ahp_results"),
    )
    op.create_table(
        "profile_ahp_status",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("cr_max", sa.Numeric(6, 4), nullable=False),
        sa.Column("consistent", sa.Boolean(), nullable=False),
        sa.Column("matrices", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            ondelete="CASCADE",
            name="fk_profile_ahp_status_profile_id_preference_profiles",
        ),
        sa.PrimaryKeyConstraint("profile_id", name="pk_profile_ahp_status"),
    )

    op.create_table(
        "profile_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _now(),
        sa.CheckConstraint("reason IN ('create', 'edit', 'learning', 'restore')", name="ck_profile_versions_reason"),
        sa.CheckConstraint("version_no > 0", name="ck_profile_versions_version_no_positive"),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            ondelete="CASCADE",
            name="fk_profile_versions_profile_id_preference_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_profile_versions"),
        sa.UniqueConstraint("profile_id", "version_no", name="uq_profile_versions_profile_id_version_no"),
    )

    op.create_table(
        "run_method_results",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("score", sa.Numeric(6, 4), nullable=False),
        sa.CheckConstraint(f"method IN ({METHODS})", name="ck_run_method_results_method"),
        _fk_run("run_method_results"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name="fk_run_method_results_city_id_cities"),
        sa.PrimaryKeyConstraint("run_id", "method", "city_id", name="pk_run_method_results"),
    )
    op.create_table(
        "run_method_criteria",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("criterion_id", sa.BigInteger(), nullable=False),
        sa.Column("normalized_value", sa.Numeric(10, 6), nullable=False),
        sa.Column("contribution", sa.Numeric(8, 6), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id", "method", "city_id"],
            ["run_method_results.run_id", "run_method_results.method", "run_method_results.city_id"],
            ondelete="CASCADE",
            name="fk_run_method_criteria_run_method_results",
        ),
        sa.ForeignKeyConstraint(["criterion_id"], ["criteria.id"], name="fk_run_method_criteria_criterion_id_criteria"),
        sa.PrimaryKeyConstraint("run_id", "method", "city_id", "criterion_id", name="pk_run_method_criteria"),
    )
    op.create_table(
        "run_consensus",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("borda", sa.SmallInteger(), nullable=False),
        _fk_run("run_consensus"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name="fk_run_consensus_city_id_cities"),
        sa.PrimaryKeyConstraint("run_id", "city_id", name="pk_run_consensus"),
    )
    op.create_table(
        "run_agreement",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("same_leader", sa.Boolean(), nullable=False),
        sa.Column("kendall_w", sa.Numeric(5, 4), nullable=False),
        sa.Column("vikor_c1", sa.Boolean(), nullable=True),
        sa.Column("vikor_c2", sa.Boolean(), nullable=True),
        sa.CheckConstraint("kendall_w BETWEEN 0 AND 1", name="ck_run_agreement_kendall_w_range"),
        _fk_run("run_agreement"),
        sa.PrimaryKeyConstraint("run_id", name="pk_run_agreement"),
    )
    op.create_table(
        "run_matrix",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("matrix", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _fk_run("run_matrix"),
        sa.PrimaryKeyConstraint("run_id", name="pk_run_matrix"),
    )
    op.create_table(
        "run_sensitivity",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _now(),
        sa.CheckConstraint(f"method IN ({METHODS})", name="ck_run_sensitivity_method"),
        _fk_run("run_sensitivity"),
        sa.PrimaryKeyConstraint("run_id", "method", name="pk_run_sensitivity"),
    )
    op.create_table(
        "run_explanations",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        _now(),
        sa.CheckConstraint("mode IN ('llm', 'template')", name="ck_run_explanations_mode"),
        _fk_run("run_explanations"),
        sa.PrimaryKeyConstraint("run_id", name="pk_run_explanations"),
    )

    op.create_table(
        "selection_ratings",
        sa.Column("selection_id", sa.BigInteger(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        _now(),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_selection_ratings_rating_range"),
        sa.ForeignKeyConstraint(
            ["selection_id"],
            ["selections.id"],
            ondelete="CASCADE",
            name="fk_selection_ratings_selection_id_selections",
        ),
        sa.PrimaryKeyConstraint("selection_id", name="pk_selection_ratings"),
    )
    op.create_table(
        "selection_rating_criteria",
        sa.Column("selection_id", sa.BigInteger(), nullable=False),
        sa.Column("criterion_id", sa.BigInteger(), nullable=False),
        sa.Column("sentiment", sa.Text(), nullable=False),
        sa.CheckConstraint("sentiment IN ('liked', 'disliked')", name="ck_selection_rating_criteria_sentiment"),
        sa.ForeignKeyConstraint(
            ["selection_id"],
            ["selection_ratings.selection_id"],
            ondelete="CASCADE",
            name="fk_selection_rating_criteria_selection_id_selection_ratings",
        ),
        sa.ForeignKeyConstraint(
            ["criterion_id"], ["criteria.id"], name="fk_selection_rating_criteria_criterion_id_criteria"
        ),
        sa.PrimaryKeyConstraint("selection_id", "criterion_id", name="pk_selection_rating_criteria"),
    )
    op.create_table(
        "selection_route_items",
        sa.Column("selection_id", sa.BigInteger(), nullable=False),
        sa.Column("day_no", sa.SmallInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("attraction_id", sa.BigInteger(), nullable=False),
        sa.Column("arrive_time", sa.Time(), nullable=False),
        sa.Column("depart_time", sa.Time(), nullable=False),
        sa.Column("travel_min", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("day_no BETWEEN 1 AND 14", name="ck_selection_route_items_day_no_range"),
        sa.CheckConstraint("position >= 1", name="ck_selection_route_items_position_positive"),
        sa.CheckConstraint("travel_min >= 0", name="ck_selection_route_items_travel_nonnegative"),
        sa.CheckConstraint("depart_time >= arrive_time", name="ck_selection_route_items_depart_after_arrive"),
        sa.ForeignKeyConstraint(
            ["selection_id"],
            ["selections.id"],
            ondelete="CASCADE",
            name="fk_selection_route_items_selection_id_selections",
        ),
        sa.ForeignKeyConstraint(
            ["attraction_id"], ["attractions.id"], name="fk_selection_route_items_attraction_id_attractions"
        ),
        sa.PrimaryKeyConstraint("selection_id", "day_no", "position", name="pk_selection_route_items"),
    )

    op.create_table(
        "kb_import_jobs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("entity", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("created", sa.Integer(), nullable=False),
        sa.Column("updated", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        _now(),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("entity IN ('cities', 'hotels', 'attractions', 'climate')", name="ck_kb_import_jobs_entity"),
        sa.CheckConstraint("status IN ('validated', 'imported', 'failed')", name="ck_kb_import_jobs_status"),
        sa.CheckConstraint(
            "total >= 0 AND created >= 0 AND updated >= 0 AND skipped >= 0", name="ck_kb_import_jobs_counters"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], ondelete="SET NULL", name="fk_kb_import_jobs_created_by_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_kb_import_jobs"),
    )
    op.create_table(
        "kb_import_errors",
        sa.Column("job_id", sa.BigInteger(), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("field", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"], ["kb_import_jobs.id"], ondelete="CASCADE", name="fk_kb_import_errors_job_id_kb_import_jobs"
        ),
        sa.PrimaryKeyConstraint("job_id", "row_no", "field", name="pk_kb_import_errors"),
    )


def downgrade() -> None:
    for name in (
        "kb_import_errors",
        "kb_import_jobs",
        "selection_route_items",
        "selection_rating_criteria",
        "selection_ratings",
        "run_explanations",
        "run_sensitivity",
        "run_matrix",
        "run_agreement",
        "run_consensus",
        "run_method_criteria",
        "run_method_results",
        "profile_versions",
        "profile_ahp_status",
        "profile_ahp_results",
        "profile_ahp_comparisons",
    ):
        op.drop_table(name)
    op.drop_constraint("ck_preference_profiles_weight_mode", "preference_profiles", type_="check")
    op.drop_column("preference_profiles", "weight_mode")
