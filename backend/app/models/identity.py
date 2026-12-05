"""Identidad, configuración y auditoría (`docs/04` §1.1).

El campo `updated_at` solo existe donde lo exige la documentación.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ExecutiveProfile(Base):
    """Perfil público del ejecutivo (reparto y WhatsApp)."""

    __tablename__ = "executive_profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(120))
    experience: Mapped[str | None] = mapped_column(Text)
    whatsapp_e164: Mapped[str | None] = mapped_column(String(20))
    public_email: Mapped[str | None] = mapped_column(String(254))
    avatar_key: Mapped[str | None] = mapped_column(String(255))
    accepts_assignments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sales_goal: Mapped[int | None] = mapped_column(Integer)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    event_date: Mapped[str | None] = mapped_column(String(50))
    venue: Mapped[str | None] = mapped_column(String(200))
    goals: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class SenderAccount(Base):
    """Cuenta de envío; las contraseñas SMTP solo viven en n8n (`docs/02` §1.1)."""

    __tablename__ = "sender_accounts"
    __table_args__ = (
        CheckConstraint("status IN ('activa', 'pausada', 'error')", name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="activa")
    daily_cap: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    warmup_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    n8n_credential: Mapped[str | None] = mapped_column(String(120))


class OrganizationSettings(Base):
    """Ajustes por clave; los valores válidos están en `docs/04` §1.1."""

    __tablename__ = "organization_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AuditLog(Base):
    """Sin `updated_at` (`docs/04` §1.1)."""

    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint("actor_kind IN ('usuario', 'sistema')", name="actor_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="usuario")
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    entity: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(40), nullable=False)
    diff: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
