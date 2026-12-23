"""Esquemas Pydantic del módulo `reservations`."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.modules.companies.schemas import ContactIn
from app.modules.reservations.models import Reservation


class ReserveStand(BaseModel):
    lead_id: int
    package_id: int | None = None
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    final_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=500)


class SellReservation(BaseModel):
    total_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    advance_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    #: Moneda de la venta (`docs/03` §4.3); si no viene, la de la reserva.
    currency: str | None = Field(default=None, max_length=8)
    proof_key: str | None = Field(default=None, max_length=255)
    contract_key: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=500)


class LeadSellItem(BaseModel):
    """Stand (reserva) de la oportunidad incluido en la venta (`docs/03` §4.3).

    `package_id` es el paquete final de la línea; `None` = sin paquete («Beneficios
    básicos»). El paquete incluye el stand y reemplaza su precio (`docs/04` §1.8).
    """

    reservation_id: int
    package_id: int | None = None


class LeadSell(BaseModel):
    """«Registrar venta» multi-línea de una oportunidad (`docs/03` §4.3)."""

    items: list[LeadSellItem] = Field(min_length=1, max_length=20)
    total_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    #: Motivo obligatorio cuando el monto difiere del calculado (`docs/03` §4.3).
    adjust_reason: str | None = Field(default=None, max_length=200)
    advance_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, max_length=8)
    proof_key: str | None = Field(default=None, max_length=255)
    contract_key: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=500)


class ReleaseReservation(BaseModel):
    reason: str = Field(min_length=1, max_length=200)
    #: Descarte explícito del lead; sin este valor el lead permanece en su etapa
    #: (`docs/06` AF-07).
    stage: str | None = Field(
        default=None,
        pattern="^(nuevo|contactado|interesado|propuesta_enviada|negociacion|descartado)$",
    )


class CancelReservation(BaseModel):
    reason: str = Field(min_length=1, max_length=200)
    stage: str | None = Field(
        default=None,
        pattern="^(nuevo|contactado|interesado|propuesta_enviada|negociacion|descartado)$",
    )


class ExtendNegotiation(BaseModel):
    """Extensión excepcional del plazo (`docs/12` DEC-08): motivo y vencimiento nuevo."""

    reason: str = Field(min_length=1, max_length=500)
    new_expires_at: datetime


class DirectSaleItem(BaseModel):
    stand_id: int
    package_id: int | None = None
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    final_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class DirectSaleCompany(BaseModel):
    legal_name: str = Field(min_length=1, max_length=200)
    country: str = Field(min_length=1, max_length=60)
    tax_id: str | None = Field(default=None, max_length=40)
    rubro_id: int | None = None


class DirectSale(BaseModel):
    company_id: int | None = None
    company: DirectSaleCompany | None = None
    #: Contacto opcional de la venta (`docs/03` §3.5.1).
    contact: ContactIn | None = None
    items: list[DirectSaleItem] = Field(min_length=1)
    executive_id: int | None = None
    total_amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    advance_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    #: Moneda declarada (`docs/03` §3.5.1); si no viene, la del snapshot de precio.
    currency: str | None = Field(default=None, max_length=8)
    #: Fecha de la venta (`docs/03` §3.5.1); por defecto, la hora de registro.
    sale_date: datetime | None = None
    proof_key: str | None = Field(default=None, max_length=255)
    contract_key: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=500)


def reservation_out(reservation: Reservation) -> dict[str, Any]:
    return {
        "id": reservation.id,
        "lead_id": reservation.lead_id,
        "stand_id": reservation.stand_id,
        "package_id": reservation.package_id,
        "executive_id": reservation.executive_id,
        "status": reservation.status,
        "reserved_at": reservation.reserved_at,
        "initial_hold_expires_at": reservation.initial_hold_expires_at,
        "negotiation_started_at": reservation.negotiation_started_at,
        "negotiation_expires_at": reservation.negotiation_expires_at,
        "sold_at": reservation.sold_at,
        "expired_at": reservation.expired_at,
        "cancelled_at": reservation.cancelled_at,
        "total_amount": reservation.total_amount,
        "advance_amount": reservation.advance_amount,
        "currency": reservation.currency,
        "proof_key": reservation.proof_key,
        "contract_key": reservation.contract_key,
        "price_snapshot": reservation.price_snapshot,
        "notes": reservation.notes,
    }
