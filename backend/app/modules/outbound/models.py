"""Modelo ORM del módulo `outbound`: Cola de envíos y lista de exclusión (docs/04 §1.4)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SuppressionList(Base):
    """Lista de exclusión (`docs/04` §1.3)."""

    __tablename__ = "suppression_list"
    __table_args__ = (
        CheckConstraint("kind IN ('email', 'dominio', 'telefono')", name="kind"),
        UniqueConstraint("kind", "value", name="uq_suppression_list_kind_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[str] = mapped_column(String(254), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(40))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

OUTBOUND_KINDS = ("invitacion", "constancia", "documento", "nutricion", "interno")


class OutboundMessage(Base):
    """Cola de envíos: la API nunca abre SMTP (`AGENTS.md` regla 4)."""

    __tablename__ = "outbound_messages"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('invitacion', 'constancia', 'documento', 'nutricion', 'interno')", name="kind"
        ),
        CheckConstraint(
            "status IN ('en_cola', 'enviando', 'enviado', 'fallido', 'cancelado', 'omitido')",
            name="status",
        ),
        Index("ix_outbound_messages_status_scheduled_at", "status", "scheduled_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    to_address: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    #: Buzón central EMC (`docs/04` §4.3): `From` y `Reply-To` nunca son del
    #: ejecutivo ni del cliente (DEC-07).
    from_address: Mapped[str] = mapped_column(String(254), nullable=False)
    reply_to: Mapped[str | None] = mapped_column(String(254))
    sender_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("sender_accounts.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="en_cola")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(64))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
