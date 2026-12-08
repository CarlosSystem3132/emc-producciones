"""Alinea columnas omitidas en la migración del esquema completo.

Revision ID: 0007
Revises: 0006
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.alter_column("companies", "created_at", server_default=None)
    op.add_column(
        "documents",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.alter_column("documents", "created_at", server_default=None)
    op.alter_column("organization_settings", "value", nullable=False)
    op.alter_column("sender_accounts", "daily_cap", nullable=True)


def downgrade() -> None:
    op.alter_column("sender_accounts", "daily_cap", nullable=False)
    op.alter_column("organization_settings", "value", nullable=True)
    op.drop_column("documents", "created_at")
    op.drop_column("companies", "created_at")
