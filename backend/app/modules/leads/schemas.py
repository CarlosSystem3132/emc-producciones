"""Esquemas Pydantic del módulo `leads`."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.modules.leads.models import Activity, Lead, LeadItem


class PublicRequestStand(BaseModel):
    stand_id: int = Field(gt=0)
    package_id: int | None = Field(default=None, gt=0)


class ConstanciaRecover(BaseModel):
    """Recuperación de la constancia por código (`docs/05` §1.1).

    Exige el correo de la solicitud además del código: los códigos son
    consecutivos y la constancia contiene datos de la empresa.
    """

    correo: EmailStr


class PublicRequest(BaseModel):
    empresa: str = Field(min_length=2, max_length=150)
    correo: EmailStr
    rubro: str = Field(min_length=1, max_length=80)
    pais: str = Field(pattern="^(Bolivia|Perú|Brasil|Argentina|Otro)$")
    whatsapp: str = Field(min_length=8, max_length=30)
    stands: list[PublicRequestStand] = Field(default_factory=list, max_length=3)
    #: Origen del lead (`docs/04` §1.3): el sitio envía `web`, el botón flotante
    #: `whatsapp` y el chat `chat`.
    origin: str = Field(default="web", pattern="^(web|whatsapp|chat)$")
    #: Conversación del chat que originó la solicitud (AF-06, `docs/06` §2).
    conversation_id: int | None = Field(default=None, gt=0)
    web: str | None = None
    turnstile_token: str | None = None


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


def lead_out(lead: Lead) -> dict[str, Any]:
    return {
        "id": lead.id,
        "code": lead.code,
        "company_id": lead.company_id,
        "contact_id": lead.contact_id,
        "executive_id": lead.executive_id,
        "stage": lead.stage,
        "origin": lead.origin,
        "message": lead.message,
        "first_contact_at": lead.first_contact_at,
        "last_activity_at": lead.last_activity_at,
        "next_action_at": lead.next_action_at,
        "discard_reason": lead.discard_reason,
    }


def lead_item_out(item: LeadItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "lead_id": item.lead_id,
        "stand_id": item.stand_id,
        "package_id": item.package_id,
        "list_price": item.list_price,
        "final_price": item.final_price,
        "discount_pct": item.discount_pct,
        "price_snapshot": item.price_snapshot,
    }


def activity_out(activity: Activity) -> dict[str, Any]:
    return {
        "id": activity.id,
        "lead_id": activity.lead_id,
        "company_id": activity.company_id,
        "user_id": activity.user_id,
        "type": activity.type,
        "summary": activity.summary,
        "occurred_at": activity.occurred_at,
        "next_action_at": activity.next_action_at,
    }
