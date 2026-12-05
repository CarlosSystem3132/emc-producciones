"""Esquemas comerciales: empresas, importación, oportunidades y reservas."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class ContactIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    position: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    whatsapp_e164: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    is_primary: bool = True


class CompanyCreate(BaseModel):
    legal_name: str = Field(min_length=1, max_length=200)
    country: str = Field(min_length=1, max_length=60)
    department: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=80)
    rubro_id: int | None = None
    tax_id: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)
    social: dict[str, Any] | None = None
    owner_executive_id: int | None = None
    contact: ContactIn | None = None


class CompanyPatch(BaseModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=200)
    country: str | None = Field(default=None, min_length=1, max_length=60)
    department: str | None = Field(default=None, max_length=80)
    city: str | None = Field(default=None, max_length=80)
    rubro_id: int | None = None
    tax_id: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)
    social: dict[str, Any] | None = None
    owner_executive_id: int | None = None
    status: str | None = Field(default=None, pattern="^(prospecto|en_gestion|cliente|descartada)$")


class DoNotContact(BaseModel):
    reason: str | None = Field(default=None, max_length=200)


class BulkReassign(BaseModel):
    company_ids: list[int] = Field(min_length=1)
    executive_id: int


class ImportCreate(BaseModel):
    filename: str | None = Field(default=None, max_length=200)
    rows: list[dict[str, Any]] = Field(min_length=1)


class ImportOwner(BaseModel):
    owner_executive_id: int | None = None


class DuplicateResolve(BaseModel):
    action: str = Field(pattern="^(vincular|distinto|fusionar|revision)$")
    reason: str | None = Field(default=None, max_length=200)


class LeadPatch(BaseModel):
    message: str | None = None
    next_action_at: datetime | None = None
    contact_id: int | None = None


class ActivityCreate(BaseModel):
    type: str = Field(pattern="^(llamada|whatsapp|correo|reunion|nota|sistema)$")
    summary: str = Field(min_length=1)
    next_action_at: datetime | None = None


class StageChange(BaseModel):
    stage: str = Field(
        pattern="^(nuevo|contactado|interesado|propuesta_enviada|negociacion|reservado|vendido|descartado)$"
    )
    reason: str | None = Field(default=None, max_length=200)


class Discard(BaseModel):
    reason: str = Field(min_length=1, max_length=200)


class Reassign(BaseModel):
    executive_id: int | None = None


class ReserveStand(BaseModel):
    lead_id: int
    package_id: int | None = None
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    final_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=500)


class SellReservation(BaseModel):
    total_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    advance_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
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
    proof_key: str | None = Field(default=None, max_length=255)
    contract_key: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=500)


class SettingsPut(BaseModel):
    value: Any


class RubroCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    priority: int = 0
    active: bool = True


class EventPut(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    event_date: str | None = Field(default=None, max_length=50)
    venue: str | None = Field(default=None, max_length=200)
    goals: dict[str, Any] | None = None
