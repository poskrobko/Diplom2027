"""Переход на белорусские рубли: цены и бюджеты пересчитаны, колонки *_usd → *_byn.

Курс фиксированный — 2,98 Br за доллар (НБРБ на 05.11.2026), суммы округлены до целых рублей,
как в seed/*.json. Пересчитываются также снимки профилей и тексты сохранённых запусков и подборок.

Revision ID: cw0002
Revises: cw0001
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "cw0002"
down_revision: str | Sequence[str] | None = "cw0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RATE = "2.98"
BYN_SIGN = ""
COLUMNS = (
    ("cities", "avg_daily_cost"),
    ("cities", "flight_price"),
    ("hotels", "price_per_night"),
    ("attractions", "price"),
)
BUDGET_CHECK = op.f("ck_preference_profiles_budget_range")
COST_CRITERIA = "SELECT id FROM criteria WHERE code IN ('trip_cost', 'price_per_night')"
_MONEY_RE = re.compile(r"(\d{1,3}(?:[  ]\d{3})+|\d+)\s?\$")


def _money_to_byn(text: str) -> str:
    """«1 850 $» в готовых текстах → сумма в рублях со знаком рубля."""

    def repl(m: re.Match[str]) -> str:
        usd = int(re.sub(r"\D", "", m.group(1)))
        return f"{int(usd * float(RATE) + 0.5):,}".replace(",", " ") + " " + BYN_SIGN

    return _MONEY_RE.sub(repl, text)


def _convert_texts(table: str, key: tuple[str, ...], column: str) -> None:
    conn = op.get_bind()
    cols = ", ".join((*key, column))
    where = " AND ".join(f"{k} = :{k}" for k in key)
    rows = conn.execute(sa.text(f"SELECT {cols} FROM {table} WHERE {column} LIKE '%$%'")).mappings().all()
    for row in rows:
        conn.execute(
            sa.text(f"UPDATE {table} SET {column} = :value WHERE {where}"),
            {**{k: row[k] for k in key}, "value": _money_to_byn(row[column])},
        )


def upgrade() -> None:
    for table, name in COLUMNS:
        op.alter_column(table, f"{name}_usd", new_column_name=f"{name}_byn")
        op.execute(f"UPDATE {table} SET {name}_byn = ROUND({name}_byn * {RATE})")

    op.drop_constraint(BUDGET_CHECK, "preference_profiles", type_="check")
    op.alter_column("preference_profiles", "budget_usd", new_column_name="budget_byn")
    op.execute(
        f"UPDATE preference_profiles SET budget_byn = LEAST(300000, GREATEST(300, ROUND(budget_byn * {RATE})))"
        " WHERE budget_byn IS NOT NULL"
    )
    op.create_check_constraint(
        BUDGET_CHECK, "preference_profiles", "budget_byn IS NULL OR budget_byn BETWEEN 300 AND 300000"
    )

    op.execute(
        f"""
        UPDATE recommendation_runs
        SET profile_snapshot = jsonb_set(
            profile_snapshot #- '{{constraints,budget_usd}}',
            '{{constraints,budget_byn}}',
            CASE WHEN jsonb_typeof(profile_snapshot #> '{{constraints,budget_usd}}') = 'number'
                 THEN to_jsonb(LEAST(300000, GREATEST(300,
                      ROUND((profile_snapshot #>> '{{constraints,budget_usd}}')::numeric * {RATE}))))
                 ELSE 'null'::jsonb END)
        WHERE profile_snapshot -> 'constraints' ? 'budget_usd'
        """
    )
    op.execute(
        f"UPDATE run_result_criteria SET raw_value = raw_value * {RATE} WHERE criterion_id IN ({COST_CRITERIA})"
    )
    _convert_texts("run_exclusions", ("run_id", "city_id"), "reason_text")
    _convert_texts("selections", ("id",), "explanation")
    # Справочник критериев при запуске только дополняется, поэтому описание обновляется здесь.
    op.execute(f"UPDATE criteria SET description = replace(description, 'USD', '{BYN_SIGN}') WHERE code = 'price_per_night'")


def downgrade() -> None:
    # Готовые тексты запусков и подборок обратно не пересчитываются: это журнал, а не данные расчёта.
    op.execute(f"UPDATE criteria SET description = replace(description, '{BYN_SIGN}', 'USD') WHERE code = 'price_per_night'")
    op.execute(
        f"UPDATE run_result_criteria SET raw_value = raw_value / {RATE} WHERE criterion_id IN ({COST_CRITERIA})"
    )
    op.execute(
        f"""
        UPDATE recommendation_runs
        SET profile_snapshot = jsonb_set(
            profile_snapshot #- '{{constraints,budget_byn}}',
            '{{constraints,budget_usd}}',
            CASE WHEN jsonb_typeof(profile_snapshot #> '{{constraints,budget_byn}}') = 'number'
                 THEN to_jsonb(LEAST(100000, GREATEST(100,
                      ROUND((profile_snapshot #>> '{{constraints,budget_byn}}')::numeric / {RATE}))))
                 ELSE 'null'::jsonb END)
        WHERE profile_snapshot -> 'constraints' ? 'budget_byn'
        """
    )
    op.drop_constraint(BUDGET_CHECK, "preference_profiles", type_="check")
    op.execute(
        f"UPDATE preference_profiles SET budget_byn = LEAST(100000, GREATEST(100, ROUND(budget_byn / {RATE})))"
        " WHERE budget_byn IS NOT NULL"
    )
    op.alter_column("preference_profiles", "budget_byn", new_column_name="budget_usd")
    op.create_check_constraint(
        BUDGET_CHECK, "preference_profiles", "budget_usd IS NULL OR budget_usd BETWEEN 100 AND 100000"
    )
    for table, name in COLUMNS:
        op.execute(f"UPDATE {table} SET {name}_byn = ROUND({name}_byn / {RATE}, 2)")
        op.alter_column(table, f"{name}_byn", new_column_name=f"{name}_usd")
