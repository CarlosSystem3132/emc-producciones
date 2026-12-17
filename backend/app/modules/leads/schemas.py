"""Esquemas Pydantic del módulo `leads`."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.modules.leads.models import Activity, Lead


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


class ChangeStand(BaseModel):
    """«Cambiar stand» (`docs/04` §6.4).

    `stand_id` es el stand actual de la línea y `new_stand_id` el que la sustituye.
    `package_id` se omite para mantener el paquete, se informa como `null` para
    dejar la línea con los beneficios básicos o se informa con el nuevo paquete.
    """

    stand_id: int = Field(gt=0)
    new_stand_id: int = Field(gt=0)
    package_id: int | None = Field(default=None, gt=0)
    discount_pct: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    final_price: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )


class AddStand(BaseModel):
    """«Agregar stand» (`docs/04` §6.4): un stand disponible a la oportunidad."""

    stand_id: int = Field(gt=0)
    package_id: int | None = Field(default=None, gt=0)
    discount_pct: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    final_price: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )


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
