"""Modelo ORM del módulo `reservations`: reservas, negociación, ventas y venta directa.

Estados y plazos según `docs/04` §1.3, §2, §4.2 y §7.5. La reserva tiene dos plazos
excluyentes: `initial_hold_expires_at` (bloqueo web) y `negotiation_expires_at`
(después de «Iniciar negociación»). Una reserva confirmada (`reservado`) no vence
por temporizador; solo la venta o la cancelación la cierran.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

#: Bloqueo web del formulario público; vence a los `hold.minutes`.
RES_BLOQUEO_TEMPORAL = "bloqueo_temporal"
#: El ejecutivo inició negociación; vence a los `negotiation.minutes`.
RES_EN_NEGOCIACION = "en_negociacion"
#: Confirmada por el cliente: sin vencimiento de negociación (`docs/04` §4.2).
RES_RESERVADO = "reservado"
RES_VENDIDO = "vendido"
RES_EXPIRADA = "expirada"
RES_CANCELADA = "cancelada"

RESERVATION_STATUSES = (
    RES_BLOQUEO_TEMPORAL,
    RES_EN_NEGOCIACION,
    RES_RESERVADO,
    RES_VENDIDO,
    RES_EXPIRADA,
    RES_CANCELADA,
)

#: Ocupan el índice único parcial de reservas activas (`docs/04` §4.2):
#: `expirada` y `cancelada` no lo ocupan.
ACTIVE_RESERVATION_STATUSES = (
    RES_BLOQUEO_TEMPORAL,
    RES_EN_NEGOCIACION,
    RES_RESERVADO,
    RES_VENDIDO,
)


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('bloqueo_temporal', 'en_negociacion', 'reservado',"
            " 'vendido', 'expirada', 'cancelada')",
            name="status",
        ),
        # A lo sumo una reserva activa por stand (`docs/04` §1.7 y §4.2).
        Index(
            "uq_reservations_stand_activa",
            "stand_id",
            unique=True,
            postgresql_where=text(
                "status IN ('bloqueo_temporal', 'en_negociacion', 'reservado', 'vendido')"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    stand_id: Mapped[int] = mapped_column(ForeignKey("stands.id"), nullable=False)
    package_id: Mapped[int | None] = mapped_column(ForeignKey("packages.id", ondelete="SET NULL"))
    executive_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RES_BLOQUEO_TEMPORAL
    )
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Plazos excluyentes (`docs/04` §4.2).
    initial_hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    negotiation_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    negotiation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    advance_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="$us")
    proof_key: Mapped[str | None] = mapped_column(String(255))
    contract_key: Mapped[str | None] = mapped_column(String(255))
    price_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)


class ReservationExtension(Base):
    """Extensión excepcional del plazo de negociación (`docs/04` §1.3 y §4.2).

    Solo el administrador extiende, con motivo obligatorio y auditoría
    (`docs/12` DEC-08). Cada extensión es una fila; no se sobrescribe el historial.
    """

    __tablename__ = "reservation_extensions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reservation_id: Mapped[int] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    old_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    new_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
