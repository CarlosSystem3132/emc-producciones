"""Esquemas Pydantic del módulo `companies`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.companies.models import Company, Contact, Rubro


class ContactIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    position: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    whatsapp_e164: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    is_primary: bool = True


class ContactPatch(BaseModel):
    """Edición de contacto (`docs/03` §3.2): datos y contacto principal."""

    full_name: str | None = Field(default=None, max_length=120)
    position: str | None = Field(default=None, max_length=120)
    email: EmailStr | None = None
    whatsapp_e164: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    is_primary: bool | None = None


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
    """Reasignación de cartera (`docs/03` §3.2 y §3.9): ejecutivo elegido o
    reparto equitativo por menor cartera activa (`docs/03` §3.2.2)."""

    company_ids: list[int] = Field(min_length=1)
    executive_id: int | None = None
    assignment_mode: str = Field(
        default="ejecutivo_especifico",
        pattern="^(ejecutivo_especifico|equitativa)$",
    )


class BulkDoNotContact(BaseModel):
    """«Marcar No contactar» masivo (`docs/03` §3.2, `docs/06` AF-09)."""

    company_ids: list[int] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=200)


class CompanyInvite(BaseModel):
    """«Invitar» sobre una selección (`docs/03` §3.8, `docs/06` AF-04 modo manual)."""

    model_config = ConfigDict(extra="forbid")

    company_ids: list[int] = Field(min_length=1, max_length=200)


def contact_out(contact: Contact) -> dict[str, Any]:
    return {
        "id": contact.id,
        "company_id": contact.company_id,
        "full_name": contact.full_name,
        "position": contact.position,
        "email": contact.email,
        "whatsapp_e164": contact.whatsapp_e164,
        "phone": contact.phone,
        "is_primary": contact.is_primary,
        "email_valid": contact.email_valid,
    }


def company_out(
    company: Company, states: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Respuesta de empresa con las tres dimensiones de estado separadas.

    `states` es el dict de `companies.states.compute_company_states`; si no se
    provee, se devuelven las dimensiones vacías (la empresa existe pero aún no
    se derivaron). La dimensión **Informativo** es una lista de tipos de
    documento alcanzados, la de **Venta** el estado del proceso comercial y la
    de **Seguimiento** el resumen de la línea de tiempo de actividades.
    """
    states = states or {}
    seguimiento = states.get("seguimiento") or {}
    return {
        "id": company.id,
        "legal_name": company.legal_name,
        "normalized_name": company.normalized_name,
        "rubro_id": company.rubro_id,
        "country": company.country,
        "department": company.department,
        "city": company.city,
        "tax_id": company.tax_id,
        "website": company.website,
        "social": company.social,
        "origin": company.origin,
        "owner_executive_id": company.owner_executive_id,
        "contact_status": company.contact_status,
        "do_not_contact": company.do_not_contact,
        "status": company.status,
        "invited_at": company.invited_at,
        "created_at": company.created_at,
        "created_by": company.created_by,
        # Tres dimensiones independientes (no unificadas).
        "sale_state": states.get("sale_state", "en_prospeccion"),
        "sale_state_label": states.get("sale_state_label", "En prospección"),
        "informative": states.get("informative", []),
        "seguimiento": {
            "activities_count": seguimiento.get("activities_count", 0),
            "last_activity_type": seguimiento.get("last_activity_type"),
            "last_activity_at": seguimiento.get("last_activity_at"),
        },
    }


def rubro_out(rubro: Rubro) -> dict[str, Any]:
    return {
        "id": rubro.id,
        "name": rubro.name,
        "priority": rubro.priority,
        "active": rubro.active,
    }
