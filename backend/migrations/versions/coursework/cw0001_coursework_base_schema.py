"""Базовая схема редакции coursework (docs/contracts/02-db-schema.md).

Справочники критериев, категорий и удобств наполняются командой `python -m app.cli migrate`
(синхронизация с shared/*.json), а не этой ревизией: так данные не «застывают» в истории миграций.

Revision ID: cw0001
Revises:
Create Date: 2026-10-27 21:14:09.099736
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "cw0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("coursework",)
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "amenities",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_amenities")),
        sa.UniqueConstraint("code", name=op.f("uq_amenities_code")),
    )
    op.create_table(
        "attraction_categories",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attraction_categories")),
        sa.UniqueConstraint("code", name=op.f("uq_attraction_categories_code")),
    )
    op.create_table(
        "countries",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("iso_code", sa.String(length=2), nullable=False),
        sa.Column("visa_regime", sa.Text(), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "visa_regime IN ('none', 'on_arrival', 'evisa', 'required')", name=op.f("ck_countries_visa_regime")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_countries")),
        sa.UniqueConstraint("iso_code", name=op.f("uq_countries_iso_code")),
        sa.UniqueConstraint("name", name=op.f("uq_countries_name")),
    )
    op.create_table(
        "criteria",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("value_source", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("direction IN ('max', 'min')", name=op.f("ck_criteria_direction")),
        sa.CheckConstraint("level IN ('city', 'hotel')", name=op.f("ck_criteria_level")),
        sa.CheckConstraint(
            "value_source IN ('expert', 'computed', 'catalog', 'ai')", name=op.f("ck_criteria_value_source")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_criteria")),
        sa.UniqueConstraint("code", name=op.f("uq_criteria_code")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name_enc", sa.LargeBinary(), nullable=False),
        sa.Column("role", sa.Text(), server_default=sa.text("'tourist'"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("role IN ('tourist', 'expert', 'admin')", name=op.f("ck_users_role")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lower")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "ai_call_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("cached", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('ok', 'fallback', 'error')", name=op.f("ck_ai_call_log_status")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_ai_call_log_user_id_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_call_log")),
    )
    op.create_table(
        "backups",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("error_text", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('ok', 'error')", name=op.f("ck_backups_status")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_backups_created_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_backups")),
    )
    op.create_table(
        "cities",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("country_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("avg_daily_cost_usd", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("flight_price_usd", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("flight_hours", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("avg_daily_cost_usd > 0", name=op.f("ck_cities_avg_daily_cost_positive")),
        sa.CheckConstraint("flight_hours > 0", name=op.f("ck_cities_flight_hours_positive")),
        sa.CheckConstraint("flight_price_usd >= 0", name=op.f("ck_cities_flight_price_nonnegative")),
        sa.ForeignKeyConstraint(["country_id"], ["countries.id"], name=op.f("fk_cities_country_id_countries")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cities")),
        sa.UniqueConstraint("country_id", "name", name=op.f("uq_cities_country_id_name")),
    )
    op.create_index(op.f("ix_cities_country_id"), "cities", ["country_id"], unique=False)
    op.create_table(
        "preference_profiles",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), server_default=sa.text("'form'"), nullable=False),
        sa.Column("month", sa.SmallInteger(), nullable=False),
        sa.Column("nights", sa.SmallInteger(), nullable=False),
        sa.Column("adults", sa.SmallInteger(), nullable=False),
        sa.Column("children", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("budget_usd", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("visa_free_only", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("max_flight_hours", sa.Numeric(precision=4, scale=1), nullable=True),
        sa.Column("preferred_climate", sa.Text(), nullable=True),
        sa.Column("interests_text_enc", sa.LargeBinary(), nullable=True),
        sa.Column("min_stars", sa.SmallInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "preferred_climate IS NULL OR preferred_climate IN ('hot', 'warm', 'mild', 'cool')",
            name=op.f("ck_preference_profiles_preferred_climate"),
        ),
        sa.CheckConstraint("source IN ('form', 'text')", name=op.f("ck_preference_profiles_source")),
        sa.CheckConstraint("adults BETWEEN 1 AND 10", name=op.f("ck_preference_profiles_adults_range")),
        sa.CheckConstraint(
            "budget_usd IS NULL OR budget_usd BETWEEN 100 AND 100000", name=op.f("ck_preference_profiles_budget_range")
        ),
        sa.CheckConstraint("children BETWEEN 0 AND 10", name=op.f("ck_preference_profiles_children_range")),
        sa.CheckConstraint(
            "max_flight_hours IS NULL OR max_flight_hours BETWEEN 1 AND 24",
            name=op.f("ck_preference_profiles_max_flight_hours_range"),
        ),
        sa.CheckConstraint(
            "min_stars IS NULL OR min_stars BETWEEN 1 AND 5", name=op.f("ck_preference_profiles_min_stars_range")
        ),
        sa.CheckConstraint("month BETWEEN 1 AND 12", name=op.f("ck_preference_profiles_month_range")),
        sa.CheckConstraint("nights BETWEEN 1 AND 30", name=op.f("ck_preference_profiles_nights_range")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_preference_profiles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preference_profiles")),
    )
    op.create_index(op.f("ix_preference_profiles_user_id"), "preference_profiles", ["user_id"], unique=False)
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_refresh_tokens_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"], unique=False)
    op.create_table(
        "attractions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("visit_duration_min", sa.SmallInteger(), nullable=False),
        sa.Column("price_usd", sa.Numeric(precision=7, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("popularity", sa.SmallInteger(), server_default=sa.text("5"), nullable=False),
        sa.Column("opening_hours", sa.Text(), nullable=True),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("popularity BETWEEN 1 AND 10", name=op.f("ck_attractions_popularity_range")),
        sa.CheckConstraint("price_usd >= 0", name=op.f("ck_attractions_price_nonnegative")),
        sa.CheckConstraint("visit_duration_min > 0", name=op.f("ck_attractions_visit_duration_positive")),
        sa.ForeignKeyConstraint(
            ["category_id"], ["attraction_categories.id"], name=op.f("fk_attractions_category_id_attraction_categories")
        ),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_attractions_city_id_cities")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attractions")),
        sa.UniqueConstraint("city_id", "name", name=op.f("uq_attractions_city_id_name")),
    )
    op.create_index(op.f("ix_attractions_city_id"), "attractions", ["city_id"], unique=False)
    op.create_table(
        "city_climate",
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("month", sa.SmallInteger(), nullable=False),
        sa.Column("avg_temp_c", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("precipitation_mm", sa.Numeric(precision=5, scale=1), nullable=False),
        sa.Column("sea_temp_c", sa.Numeric(precision=4, scale=1), nullable=True),
        sa.CheckConstraint("month BETWEEN 1 AND 12", name=op.f("ck_city_climate_month_range")),
        sa.CheckConstraint("precipitation_mm >= 0", name=op.f("ck_city_climate_precipitation_nonnegative")),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_city_climate_city_id_cities"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("city_id", "month", name=op.f("pk_city_climate")),
    )
    op.create_table(
        "city_scores",
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("criterion_id", sa.BigInteger(), nullable=False),
        sa.Column("value", sa.Numeric(precision=3, scale=1), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.CheckConstraint("value BETWEEN 0 AND 10", name=op.f("ck_city_scores_value_range")),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_city_scores_city_id_cities"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["criterion_id"], ["criteria.id"], name=op.f("fk_city_scores_criterion_id_criteria")),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_city_scores_updated_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("city_id", "criterion_id", name=op.f("pk_city_scores")),
    )
    op.create_table(
        "hotels",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("stars", sa.SmallInteger(), nullable=False),
        sa.Column("rating", sa.Numeric(precision=3, scale=1), nullable=False),
        sa.Column("price_per_night_usd", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("distance_center_km", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("distance_center_km >= 0", name=op.f("ck_hotels_distance_nonnegative")),
        sa.CheckConstraint("price_per_night_usd > 0", name=op.f("ck_hotels_price_positive")),
        sa.CheckConstraint("rating BETWEEN 0 AND 10", name=op.f("ck_hotels_rating_range")),
        sa.CheckConstraint("stars BETWEEN 1 AND 5", name=op.f("ck_hotels_stars_range")),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_hotels_city_id_cities")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hotels")),
        sa.UniqueConstraint("city_id", "name", name=op.f("uq_hotels_city_id_name")),
    )
    op.create_index(op.f("ix_hotels_city_id"), "hotels", ["city_id"], unique=False)
    op.create_table(
        "profile_amenities",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("amenity_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["amenity_id"], ["amenities.id"], name=op.f("fk_profile_amenities_amenity_id_amenities")
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            name=op.f("fk_profile_amenities_profile_id_preference_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "amenity_id", name=op.f("pk_profile_amenities")),
    )
    op.create_table(
        "profile_excluded_countries",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("country_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["country_id"], ["countries.id"], name=op.f("fk_profile_excluded_countries_country_id_countries")
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            name=op.f("fk_profile_excluded_countries_profile_id_preference_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "country_id", name=op.f("pk_profile_excluded_countries")),
    )
    op.create_table(
        "profile_interest_categories",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["attraction_categories.id"],
            name=op.f("fk_profile_interest_categories_category_id_attraction_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            name=op.f("fk_profile_interest_categories_profile_id_preference_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "category_id", name=op.f("pk_profile_interest_categories")),
    )
    op.create_table(
        "profile_weights",
        sa.Column("profile_id", sa.BigInteger(), nullable=False),
        sa.Column("criterion_id", sa.BigInteger(), nullable=False),
        sa.Column("weight", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("weight BETWEEN 0 AND 5", name=op.f("ck_profile_weights_weight_range")),
        sa.ForeignKeyConstraint(
            ["criterion_id"], ["criteria.id"], name=op.f("fk_profile_weights_criterion_id_criteria")
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            name=op.f("fk_profile_weights_profile_id_preference_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("profile_id", "criterion_id", name=op.f("pk_profile_weights")),
    )
    op.create_table(
        "recommendation_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.BigInteger(), nullable=True),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("edition", sa.Text(), nullable=False),
        sa.Column("profile_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "warnings", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["preference_profiles.id"],
            name=op.f("fk_recommendation_runs_profile_id_preference_profiles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_recommendation_runs_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recommendation_runs")),
    )
    op.create_index(op.f("ix_recommendation_runs_user_id"), "recommendation_runs", ["user_id"], unique=False)
    op.create_table(
        "attraction_embeddings",
        sa.Column("attraction_id", sa.BigInteger(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("dim", sa.SmallInteger(), nullable=False),
        sa.Column("vector", postgresql.ARRAY(sa.REAL()), nullable=False),
        sa.Column("source_hash", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["attraction_id"],
            ["attractions.id"],
            name=op.f("fk_attraction_embeddings_attraction_id_attractions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("attraction_id", name=op.f("pk_attraction_embeddings")),
    )
    op.create_table(
        "hotel_amenities",
        sa.Column("hotel_id", sa.BigInteger(), nullable=False),
        sa.Column("amenity_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["amenity_id"], ["amenities.id"], name=op.f("fk_hotel_amenities_amenity_id_amenities")),
        sa.ForeignKeyConstraint(
            ["hotel_id"], ["hotels.id"], name=op.f("fk_hotel_amenities_hotel_id_hotels"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("hotel_id", "amenity_id", name=op.f("pk_hotel_amenities")),
    )
    op.create_table(
        "run_exclusions",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("reason_code", sa.Text(), nullable=False),
        sa.Column("reason_text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_run_exclusions_city_id_cities")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recommendation_runs.id"],
            name=op.f("fk_run_exclusions_run_id_recommendation_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "city_id", name=op.f("pk_run_exclusions")),
    )
    op.create_table(
        "run_results",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("score", sa.Numeric(precision=6, scale=4), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_run_results_city_id_cities")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recommendation_runs.id"],
            name=op.f("fk_run_results_run_id_recommendation_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "city_id", name=op.f("pk_run_results")),
    )
    op.create_table(
        "selections",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("hotel_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("month", sa.SmallInteger(), nullable=False),
        sa.Column("nights", sa.SmallInteger(), nullable=False),
        sa.Column("travelers", sa.SmallInteger(), nullable=False),
        sa.Column("city_score", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("hotel_score", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_selections_city_id_cities")),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], name=op.f("fk_selections_hotel_id_hotels")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recommendation_runs.id"],
            name=op.f("fk_selections_run_id_recommendation_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_selections_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_selections")),
    )
    op.create_index(op.f("ix_selections_user_id"), "selections", ["user_id"], unique=False)
    op.create_table(
        "run_result_criteria",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("city_id", sa.BigInteger(), nullable=False),
        sa.Column("criterion_id", sa.BigInteger(), nullable=False),
        sa.Column("raw_value", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column("normalized_value", sa.Numeric(precision=8, scale=6), nullable=False),
        sa.Column("weight", sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column("contribution", sa.Numeric(precision=8, scale=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["criterion_id"], ["criteria.id"], name=op.f("fk_run_result_criteria_criterion_id_criteria")
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "city_id"],
            ["run_results.run_id", "run_results.city_id"],
            name="fk_run_result_criteria_run_results",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "city_id", "criterion_id", name=op.f("pk_run_result_criteria")),
    )
    op.create_table(
        "selection_attractions",
        sa.Column("selection_id", sa.BigInteger(), nullable=False),
        sa.Column("attraction_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("match_score", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.ForeignKeyConstraint(
            ["attraction_id"], ["attractions.id"], name=op.f("fk_selection_attractions_attraction_id_attractions")
        ),
        sa.ForeignKeyConstraint(
            ["selection_id"],
            ["selections.id"],
            name=op.f("fk_selection_attractions_selection_id_selections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("selection_id", "attraction_id", name=op.f("pk_selection_attractions")),
    )


def downgrade() -> None:
    op.drop_table("selection_attractions")
    op.drop_table("run_result_criteria")
    op.drop_index(op.f("ix_selections_user_id"), table_name="selections")
    op.drop_table("selections")
    op.drop_table("run_results")
    op.drop_table("run_exclusions")
    op.drop_table("hotel_amenities")
    op.drop_table("attraction_embeddings")
    op.drop_index(op.f("ix_recommendation_runs_user_id"), table_name="recommendation_runs")
    op.drop_table("recommendation_runs")
    op.drop_table("profile_weights")
    op.drop_table("profile_interest_categories")
    op.drop_table("profile_excluded_countries")
    op.drop_table("profile_amenities")
    op.drop_index(op.f("ix_hotels_city_id"), table_name="hotels")
    op.drop_table("hotels")
    op.drop_table("city_scores")
    op.drop_table("city_climate")
    op.drop_index(op.f("ix_attractions_city_id"), table_name="attractions")
    op.drop_table("attractions")
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index(op.f("ix_preference_profiles_user_id"), table_name="preference_profiles")
    op.drop_table("preference_profiles")
    op.drop_index(op.f("ix_cities_country_id"), table_name="cities")
    op.drop_table("cities")
    op.drop_table("backups")
    op.drop_table("ai_call_log")
    op.drop_table("users")
    op.drop_table("criteria")
    op.drop_table("countries")
    op.drop_table("attraction_categories")
    op.drop_table("amenities")
