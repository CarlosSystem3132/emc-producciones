"""Modelo ORM del módulo `companies`: Empresas, contactos y rubros (docs/04 §1.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.core.db import Base

COMPANY_ORIGINS = ("carga_ejecutivo", "carga_admin", "web", "chat", "whatsapp")
COMPANY_STATUSES = ("prospecto", "en_gestion", "cliente", "descartada")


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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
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
