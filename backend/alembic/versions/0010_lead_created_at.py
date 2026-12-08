"""Fecha de creación de la oportunidad (`docs/03` §3.11).

Los reportes filtran por fecha de la oportunidad y calculan el tiempo de primer
contacto (`first_contact_at - created_at`), por lo que `leads` necesita
`created_at`. Las filas existentes reciben la fecha de la migración.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    now = sa.text("now()")
    op.add_column(
        "leads",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )


def downgrade() -> None:
    op.drop_column("leads", "created_at")
