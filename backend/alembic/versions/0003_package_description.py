"""Descripción pública editable para paquetes comerciales."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("packages", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("packages", "description")
