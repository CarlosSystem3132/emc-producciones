"""Fecha de la carga de importación (`docs/03` §3.2.1 y `docs/04` §1.3).

La bandeja de aprobación del administrador lista cada carga presentada con su
fecha; la tabla `imports` no tenía columna de fecha y `docs/04` §1.1 exige
`created_at` en todas las tablas salvo indicación. Las filas existentes reciben
la fecha de la propia migración.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "imports",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("imports", "created_at")
