"""`from_address` en `outbound_messages` (docs/04 §1.4 y §4.3; DEV-25).

El correo saliente fija `from_address` y `reply_to` al buzón central EMC
(`docs/12` DEC-07). La columna existía en el modelo documentado pero no en el
esquema; se agrega sin tocar el resto de la tabla.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outbound_messages",
        sa.Column("from_address", sa.String(length=254), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("outbound_messages", "from_address")
