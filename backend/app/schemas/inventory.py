"""Esquemas de inventario: zonas, stands y paquetes."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


class ZoneCreate(BaseModel):
    name: str = Field(pattern="^(este|oeste|norte|sur)$")


class StandBase(BaseModel):
    code: str | None = Field(default=None, max_length=20)
    zone_id: int | None = None
    type: str | None = Field(default=None, pattern="^(interior|exterior)$")
    area_m2: Decimal | None = Field(default=None, gt=0, max_digits=6, decimal_places=2)
    price_per_m2: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: str | None = Field(default=None, max_length=8)
    map_ref: str | None = Field(default=None, max_length=60)
    notes: str | None = None
    enabled: bool | None = None


class StandCreate(StandBase):
    code: str = Field(max_length=20)
    zone_id: int
    type: str = Field(pattern="^(interior|exterior)$")
    price_per_m2: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class StandPatch(StandBase):
    """Edición parcial de un stand (`docs/05` §3.8)."""


class StandTransition(BaseModel):
    to_status: str = Field(pattern="^(disponible|bloqueado_temporal|reservado|vendido)$")
    reason: str | None = Field(default=None, max_length=60)
    lead_stage: str | None = Field(default=None, max_length=24)


class BulkPrice(BaseModel):
    price_per_m2: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    zone_id: int | None = None
    type: str | None = Field(default=None, pattern="^(interior|exterior)$")


class PackageBase(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, max_length=8)
    benefits: list[str] | None = None
    applies_to: str | None = Field(default=None, pattern="^(interior|exterior|ambos)$")
    active: bool | None = None
    sort_order: int | None = None


class PackageCreate(PackageBase):
    name: str = Field(max_length=80)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
