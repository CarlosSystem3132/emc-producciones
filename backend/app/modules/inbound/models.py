"""Modelo ORM del módulo `inbound`: correo entrante (`docs/04` §1.4)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

INBOUND_CORRELACIONADO = "correlacionado"
INBOUND_REVISION = "revision"
INBOUND_PROCESADO = "procesado"
INBOUND_DUPLICADO = "duplicado"
INBOUND_STATUSES = (
    INBOUND_CORRELACIONADO,
    INBOUND_REVISION,
    INBOUND_PROCESADO,
    INBOUND_DUPLICADO,
)


class InboundMessage(Base):
    """Correo recibido en el buzón central, entregado por n8n (AF-03B).

    `message_id` es la clave idempotente del envío IMAP: una repetición no crea
    una fila nueva ni repite actividades ni notificaciones.
    """

    __tablename__ = "inbound_messages"
    __table_args__ = (
        CheckConstraint(
            "status IN ('correlacionado', 'revision', 'procesado', 'duplicado')",
            name="status",
        ),
        Index("ix_inbound_messages_status_received_at", "status", "received_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    in_reply_to: Mapped[str | None] = mapped_column(String(1000))
    references_header: Mapped[str | None] = mapped_column(Text)
    from_address: Mapped[str] = mapped_column(String(254), nullable=False)
    to_address: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL")
    )
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL")
    )
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    assigned_executive_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    #: Clave de almacenamiento de adjuntos si se habilita (`docs/08` §5).
    raw_key: Mapped[str | None] = mapped_column(String(254))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
