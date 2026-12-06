"""Esquemas Pydantic del módulo `stands`."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.modules.stands.models import Stand, StandEvent, Zone
from app.modules.stands.service import public_status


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
    location_label: str | None = Field(default=None, max_length=120)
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


def zone_out(zone: Zone) -> dict[str, Any]:
    return {"id": zone.id, "name": zone.name}


def stand_out(stand: Stand) -> dict[str, Any]:
    return {
        "id": stand.id,
        "code": stand.code,
        "zone_id": stand.zone_id,
        "type": stand.type,
        "area_m2": stand.area_m2,
        "price_per_m2": stand.price_per_m2,
        "currency": stand.currency,
        "status": stand.status,
        "public_status": public_status(stand),
        "enabled": stand.enabled,
        "hold_expires_at": stand.hold_expires_at,
        "held_by_lead_id": stand.held_by_lead_id,
        "map_ref": stand.map_ref,
        "location_label": stand.location_label,
        "notes": stand.notes,
        "updated_at": stand.updated_at,
    }


def stand_event_out(event: StandEvent) -> dict[str, Any]:
    return {
        "id": event.id,
        "stand_id": event.stand_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "actor_kind": event.actor_kind,
        "actor_id": event.actor_id,
        "lead_id": event.lead_id,
        "reason": event.reason,
        "created_at": event.created_at,
    }
