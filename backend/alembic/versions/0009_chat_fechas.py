"""Fecha de conversaciones y mensajes del chat (docs/03 §3.10).

El panel lista las conversaciones con su fecha y muestra la transcripción en
orden, por lo que `conversations` y `chat_messages` necesitan `created_at`. Las
conversaciones además se editan (estado, intención, lead) y llevan `updated_at`.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    now = sa.text("now()")
    op.add_column(
        "conversations",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.add_column(
        "conversations",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.add_column(
        "chat_messages",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "created_at")
    op.drop_column("conversations", "updated_at")
    op.drop_column("conversations", "created_at")
