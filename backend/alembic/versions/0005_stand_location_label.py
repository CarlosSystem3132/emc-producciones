"""Conserva la ubicación descriptiva original del plano público."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stands", sa.Column("location_label", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("stands", "location_label")
