"""Modelo comercial: empresas, contactos, oportunidades, reservas e importación
(`docs/04` §1.3, §3, §4).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

COMPANY_ORIGINS = ("carga_ejecutivo", "carga_admin", "web", "chat", "whatsapp")
COMPANY_STATUSES = ("prospecto", "en_gestion", "cliente", "descartada")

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
RESERVATION_STATUSES = ("reservado", "vendido", "cancelado")


class Rubro(Base):
    __tablename__ = "rubros"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('carga_ejecutivo', 'carga_admin', 'web', 'chat', 'whatsapp')", name="origin"
        ),
        CheckConstraint(
            "status IN ('prospecto', 'en_gestion', 'cliente', 'descartada')", name="status"
        ),
        CheckConstraint(
            "contact_status IN ('con_contacto', 'sin_contacto')", name="contact_status"
        ),
        Index("ix_companies_owner_executive_id_status", "owner_executive_id", "status"),
        Index("ix_companies_normalized_name_trgm", "normalized_name", postgresql_using="gin",
              postgresql_ops={"normalized_name": "gin_trgm_ops"}),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    rubro_id: Mapped[int | None] = mapped_column(ForeignKey("rubros.id", ondelete="SET NULL"))
    country: Mapped[str] = mapped_column(String(60), nullable=False)
    department: Mapped[str | None] = mapped_column(String(80))
    city: Mapped[str | None] = mapped_column(String(80))
    tax_id: Mapped[str | None] = mapped_column(String(40))
    website: Mapped[str | None] = mapped_column(String(200))
    social: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)
    owner_executive_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    contact_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="sin_contacto"
    )
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="prospecto")
    invited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        Index("ix_contacts_email_lower", text("lower(email)")),
        Index("ix_contacts_whatsapp_e164", "whatsapp_e164"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str | None] = mapped_column(String(120))
    position: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    whatsapp_e164: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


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


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("status IN ('reservado', 'vendido', 'cancelado')", name="status"),
        # A lo sumo una reserva activa por stand (`docs/04` §1.7).
        Index(
            "uq_reservations_stand_activa",
            "stand_id",
            unique=True,
            postgresql_where=text("status IN ('reservado', 'vendido')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    stand_id: Mapped[int] = mapped_column(ForeignKey("stands.id"), nullable=False)
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id", ondelete="SET NULL"))
    executive_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="reservado")
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    advance_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="$us")
    proof_key: Mapped[str | None] = mapped_column(String(255))
    contract_key: Mapped[str | None] = mapped_column(String(255))
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)


class AssignmentHistory(Base):
    __tablename__ = "assignment_history"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('auto', 'manual', 'reasignacion_masiva', 'bloqueo_ejecutivo')", name="reason"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    from_executive: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    to_executive: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    by_user: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class DuplicateCandidate(Base):
    __tablename__ = "duplicate_candidates"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pendiente', 'vinculado', 'distinto', 'fusionado')", name="status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_a: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    company_b: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    signals: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Import(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    filename: Mapped[str | None] = mapped_column(String(200))
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ok: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="previsualizacion")


class ImportRow(Base):
    __tablename__ = "import_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    detail: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)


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
