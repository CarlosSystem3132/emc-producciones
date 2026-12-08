"""Modelo ORM del módulo `leads`: Oportunidades, etapas y actividades (docs/04 §1.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.core.db import Base

LEAD_STAGES = (
    "nuevo",
    "contactado",
    "interesado",
    "propuesta_enviada",
    "negociacion",
    "reservado",
    "vendido",
    "descartado",
)
LEAD_OPEN_STAGES = ("nuevo", "contactado", "interesado", "propuesta_enviada", "negociacion", "reservado")

ACTIVITY_TYPES = ("llamada", "whatsapp", "correo", "reunion", "nota", "sistema")


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('nuevo', 'contactado', 'interesado', 'propuesta_enviada', 'negociacion',"
            " 'reservado', 'vendido', 'descartado')",
            name="stage",
        ),
        Index("ix_leads_executive_id_stage", "executive_id", "stage"),
        Index("ix_leads_last_activity_at", "last_activity_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    executive_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    stage: Mapped[str] = mapped_column(String(24), nullable=False, default="nuevo")
    origin: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    message: Mapped[str | None] = mapped_column(Text)
    first_contact_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discard_reason: Mapped[str | None] = mapped_column(Text)


class LeadItem(Base):
    __tablename__ = "lead_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    stand_id: Mapped[int] = mapped_column(ForeignKey("stands.id"), nullable=False)
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id", ondelete="SET NULL"))
    list_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    final_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    price_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint(
            "type IN ('llamada', 'whatsapp', 'correo', 'reunion', 'nota', 'sistema')", name="type"
        ),
        Index("ix_activities_company_id_occurred_at", "company_id", text("occurred_at DESC")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"))
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IdempotencyKey(Base):
    """Respuesta almacenada de los POST públicos con `Idempotency-Key` (`docs/04` §6).

    Decisión técnica documentada en `docs/04` §1.4: sin esta tabla la regla
    «misma clave → misma respuesta» de AF-01 no tiene dónde persistirse.
    """

    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    response: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
