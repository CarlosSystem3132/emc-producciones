"""Esquemas Pydantic del módulo `reservations`."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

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


class ReleaseReservation(BaseModel):
    reason: str = Field(min_length=1, max_length=200)
    stage: str = Field(
        default="descartado",
        pattern="^(nuevo|contactado|interesado|propuesta_enviada|negociacion|descartado)$",
    )


class CancelReservation(BaseModel):
    reason: str = Field(min_length=1, max_length=200)
    stage: str = Field(
        default="descartado",
        pattern="^(nuevo|contactado|interesado|propuesta_enviada|negociacion|descartado)$",
    )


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
        "sold_at": reservation.sold_at,
        "total_amount": reservation.total_amount,
        "advance_amount": reservation.advance_amount,
        "currency": reservation.currency,
        "proof_key": reservation.proof_key,
        "contract_key": reservation.contract_key,
        "price_snapshot": reservation.price_snapshot,
        "notes": reservation.notes,
    }
