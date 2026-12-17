"""Correo entrante del buzón central (docs/04 §1.4 y §4.3; docs/06 AF-03B).

Crea `inbound_messages`: los correos que n8n transporta por IMAP y entrega a
`POST /v1/internal/inbound/ingest`. `message_id` es la clave idempotente del
ingreso y la tabla conserva las referencias de respuesta (`in_reply_to`,
`references_header`) y la correlación con empresa, contacto, lead y ejecutivo.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INBOUND_STATUSES = "('correlacionado', 'revision', 'procesado', 'duplicado')"


def upgrade() -> None:
    op.create_table(
        "inbound_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message_id", sa.String(length=254), nullable=False, unique=True),
        sa.Column("in_reply_to", sa.String(length=1000), nullable=True),
        sa.Column("references_header", sa.Text(), nullable=True),
        sa.Column("from_address", sa.String(length=254), nullable=False),
        sa.Column("to_address", sa.String(length=254), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "contact_id",
            sa.Integer(),
            sa.ForeignKey("contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "lead_id",
            sa.Integer(),
            sa.ForeignKey("leads.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_executive_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("raw_key", sa.String(length=254), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"status IN {INBOUND_STATUSES}", name="status"),
    )
    op.create_index(
        "ix_inbound_messages_status_received_at",
        "inbound_messages",
        ["status", "received_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_inbound_messages_status_received_at", "inbound_messages")
    op.drop_table("inbound_messages")
