"""Cursor rotativo de la asignación (`docs/04` §3, decisión v1.5 AGENTS.md).

`assignment_history` lleva `created_at` (igual que `audit_log`, tabla de solo
historial) para saber **cuándo** fue seleccionado cada ejecutivo y poder
resolver los empates por cartera activa con el cursor rotativo persistente
(el menos recientemente seleccionado).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assignment_history",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    op.drop_column("assignment_history", "created_at")
