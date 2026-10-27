"""Заготовка ветки дипломных миграций (таблиц пока нет).

Ветка `diploma` — отдельный корень истории, зависящий (depends_on) от базовой ревизии курсовой.
Поэтому `upgrade coursework@head` (EDITION=coursework) её не затрагивает, а при EDITION=diploma
`python -m app.cli migrate` выполняет `upgrade heads` — применяются обе ветки. Таблицы раздела 6 контракта 02
(pairwise_comparisons, profile_versions, selection_ratings, kb_import_jobs, kb_import_errors,
route_days, route_items) добавляются следующими ревизиями этой ветки:
    alembic revision -m "..." --head diploma@head

Revision ID: dp0001
Revises: — (depends_on: cw0001)
"""

from collections.abc import Sequence

revision: str = "dp0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("diploma",)
depends_on: str | Sequence[str] | None = "cw0001"


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
