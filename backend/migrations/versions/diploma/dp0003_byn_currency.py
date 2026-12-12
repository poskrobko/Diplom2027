"""Переход на белорусские рубли: дипломные таблицы (курс и округление — как в cw0002).

Снимки версий профиля и матрицы запусков пересчитываются. Кэш чувствительности и обоснований
очищается (содержит суммы и тексты в долларах) и строится заново при следующем запросе.
Импорт, проверенный, но не применённый, отменяется: строки в нём содержат прежние поля и цены.

Revision ID: dp0003
Revises: dp0002
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "dp0003"
down_revision: str | Sequence[str] | None = "dp0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = "cw0002"

RATE = 2.98


def _scale_matrix(factor: float) -> None:
    conn = op.get_bind()
    for run_id, matrix in conn.execute(sa.text("SELECT run_id, matrix FROM run_matrix")).all():
        for alternative in matrix.get("alternatives", []):
            values = alternative.get("values", {})
            if values.get("trip_cost") is not None:
                values["trip_cost"] = round(float(values["trip_cost"]) * factor, 2)
        conn.execute(
            sa.text("UPDATE run_matrix SET matrix = CAST(:matrix AS jsonb) WHERE run_id = :run_id"),
            {"run_id": run_id, "matrix": json.dumps(matrix, ensure_ascii=False)},
        )


def upgrade() -> None:
    op.execute(
        f"""
        UPDATE profile_versions
        SET snapshot = jsonb_set(
            snapshot #- '{{constraints,budget_usd}}',
            '{{constraints,budget_byn}}',
            CASE WHEN jsonb_typeof(snapshot #> '{{constraints,budget_usd}}') = 'number'
                 THEN to_jsonb(LEAST(300000, GREATEST(300,
                      ROUND((snapshot #>> '{{constraints,budget_usd}}')::numeric * {RATE}))))
                 ELSE 'null'::jsonb END)
        WHERE snapshot -> 'constraints' ? 'budget_usd'
        """
    )
    _scale_matrix(RATE)
    op.execute("DELETE FROM run_sensitivity")
    op.execute("DELETE FROM run_explanations")
    op.execute("UPDATE kb_import_jobs SET status = 'failed', payload = NULL WHERE status = 'validated'")


def downgrade() -> None:
    op.execute(
        f"""
        UPDATE profile_versions
        SET snapshot = jsonb_set(
            snapshot #- '{{constraints,budget_byn}}',
            '{{constraints,budget_usd}}',
            CASE WHEN jsonb_typeof(snapshot #> '{{constraints,budget_byn}}') = 'number'
                 THEN to_jsonb(LEAST(100000, GREATEST(100,
                      ROUND((snapshot #>> '{{constraints,budget_byn}}')::numeric / {RATE}))))
                 ELSE 'null'::jsonb END)
        WHERE snapshot -> 'constraints' ? 'budget_byn'
        """
    )
    _scale_matrix(1 / RATE)
    op.execute("DELETE FROM run_sensitivity")
    op.execute("DELETE FROM run_explanations")
