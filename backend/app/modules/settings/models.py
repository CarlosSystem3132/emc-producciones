"""Modelo ORM del módulo `settings`: Configuración de la organización, evento y cuentas de envío (docs/04 §1.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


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
