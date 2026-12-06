"""Modelo ORM del módulo `stands`: Inventario de stands y máquina de estados (docs/04 §1.2 y §2)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

ZONE_NAMES = ("este", "oeste", "norte", "sur")
STAND_TYPES = ("interior", "exterior")

STAND_DISPONIBLE = "disponible"
STAND_BLOQUEADO_TEMPORAL = "bloqueado_temporal"
STAND_RESERVADO = "reservado"
STAND_VENDIDO = "vendido"
STAND_STATUSES = (STAND_DISPONIBLE, STAND_BLOQUEADO_TEMPORAL, STAND_RESERVADO, STAND_VENDIDO)


class Zone(Base):
    __tablename__ = "zones"
    __table_args__ = (CheckConstraint("name IN ('este', 'oeste', 'norte', 'sur')", name="name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)


class Stand(Base):
    __tablename__ = "stands"
    __table_args__ = (
        CheckConstraint("type IN ('interior', 'exterior')", name="type"),
        CheckConstraint(
            "status IN ('disponible', 'bloqueado_temporal', 'reservado', 'vendido')", name="status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    area_m2: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, server_default="9")
    price_per_m2: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="$us")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=STAND_DISPONIBLE
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    location_label: Mapped[str | None] = mapped_column(String(120))
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    held_by_lead_id: Mapped[int | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL")
    )
    map_ref: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StandEvent(Base):
    """Sin `updated_at` (`docs/04` §1.2). Toda transición escribe una fila (`AGENTS.md`)."""

    __tablename__ = "stand_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stand_id: Mapped[int] = mapped_column(ForeignKey("stands.id", ondelete="CASCADE"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_kind: Mapped[str | None] = mapped_column(String(20))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    reason: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
