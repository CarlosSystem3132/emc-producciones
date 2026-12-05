"""Modelo ORM del módulo `reservations`: Reservas, ventas y venta directa (docs/04 §1.3 y §2)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


RESERVATION_STATUSES = ("reservado", "vendido", "cancelado")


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
