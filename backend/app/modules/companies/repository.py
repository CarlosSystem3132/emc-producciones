"""Empresas: normalización, creación, seguimiento derivado y lista de exclusión
(`docs/04` §1.3, §4; `docs/05` §2.6).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Contact
from app.modules.leads.models import Activity, Lead
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.audit import service as audit_service

# Sufijos societarios que se ignoran al normalizar (`docs/04` §4).
_CORPORATE_SUFFIXES = (
    "srl", "s r l", "sa", "s a", "ltda", "sas", "eirl", "e i r l",
    "gmbh", "inc", "sasu", "s en c", "sc", "saa",
)

_SEPARATORS = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")
# Puntos y comas dentro de abreviaturas se eliminan sin dejar espacio
# (`S.R.L.` → `srl`, `S.A.` → `sa`) para que los sufijos societarios se
# reconozcan también en sus formas puntuadas (`docs/04` §4).
_ABBREV_DOTS = re.compile(r"[.,]")


def normalize_name(legal_name: str) -> str:
    """Razón social sin tildes, puntuación ni sufijos societarios (`docs/04` §4)."""
    text = unicodedata.normalize("NFKD", legal_name)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = _ABBREV_DOTS.sub("", text.lower())
    text = _SEPARATORS.sub(" ", text)
    words = [w for w in _SPACES.split(text.strip()) if w and w not in _CORPORATE_SUFFIXES]
    return " ".join(words)


def normalize_phone(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    return digits or None


def _now() -> datetime:
    return datetime.now(UTC)


async def compute_seguimientos(db: AsyncSession, companies: list[Company]) -> dict[int, str]:
    """Deriva el seguimiento de cada empresa por lotes (una consulta por tipo)."""
    if not companies:
        return {}
    ids = [c.id for c in companies]

    leads_rows = await db.execute(
        select(Lead).where(Lead.company_id.in_(ids)).order_by(Lead.id.asc())
    )
    leads_by_company: dict[int, list[Lead]] = {}
    for lead in leads_rows.scalars():
        leads_by_company.setdefault(lead.company_id, []).append(lead)

    activities_rows = await db.execute(
        select(Activity.company_id).where(Activity.company_id.in_(ids)).distinct()
    )
    with_activity = {row[0] for row in activities_rows}

    result: dict[int, str] = {}
    stage_rank = {
        "nuevo": 1, "contactado": 2, "interesado": 3, "propuesta_enviada": 4,
        "negociacion": 5, "reservado": 6, "vendido": 7, "descartado": 0,
    }
    for company in companies:
        company_leads = leads_by_company.get(company.id, [])
        open_leads = [ld for ld in company_leads if ld.stage != "descartado"]
        if open_leads:
            best = max(open_leads, key=lambda ld: stage_rank.get(ld.stage, 0))
            result[company.id] = best.stage
        elif company_leads:
            result[company.id] = company_leads[-1].stage
        elif company.invited_at is not None:
            result[company.id] = "invitada"
        elif company.id in with_activity:
            result[company.id] = "nuevo"
        else:
            result[company.id] = "sin_seguimiento"
    return result


async def create_company(
    db: AsyncSession,
    *,
    legal_name: str,
    country: str,
    origin: str,
    created_by: int | None,
    owner_executive_id: int | None = None,
    rubro_id: int | None = None,
    department: str | None = None,
    city: str | None = None,
    tax_id: str | None = None,
    website: str | None = None,
    social: dict[str, Any] | None = None,
    contact: dict[str, Any] | None = None,
) -> Company:
    company = Company(
        legal_name=legal_name,
        normalized_name=normalize_name(legal_name),
        rubro_id=rubro_id,
        country=country,
        department=department,
        city=city,
        tax_id=tax_id,
        website=website,
        social=social,
        origin=origin,
        owner_executive_id=owner_executive_id,
        created_by=created_by,
    )
    db.add(company)
    await db.flush()

    if contact:
        db.add(_build_contact(company.id, contact))
        company.contact_status = "con_contacto"
    audit_service.record(
        db, action="empresa_creada", entity="company", entity_id=company.id,
        actor_user_id=created_by, diff={"legal_name": legal_name, "origin": origin},
    )
    await db.flush()
    return company


def _build_contact(company_id: int, data: dict[str, Any]) -> Contact:
    return Contact(
        company_id=company_id,
        full_name=data.get("full_name"),
        position=data.get("position"),
        email=(data.get("email") or None),
        whatsapp_e164=normalize_phone(data.get("whatsapp_e164")),
        phone=normalize_phone(data.get("phone")),
        is_primary=bool(data.get("is_primary", True)),
        email_valid=bool(data.get("email_valid", True)),
    )


def build_contact(company_id: int, data: dict[str, Any]) -> Contact:
    return _build_contact(company_id, data)


async def mark_do_not_contact(
    db: AsyncSession,
    company: Company,
    *,
    actor_user_id: int | None,
    reason: str | None = None,
) -> None:
    """Marca «No contactar»: lista de exclusión y cancelación de envíos pendientes."""
    company.do_not_contact = True

    contacts = (
        await db.execute(select(Contact).where(Contact.company_id == company.id))
    ).scalars()
    for contact in contacts:
        if contact.email:
            domain = contact.email.split("@")[-1].lower()
            await _add_suppression(db, "email", contact.email.lower(), reason, actor_user_id)
            await _add_suppression(db, "dominio", domain, reason, actor_user_id)
        for phone in (contact.whatsapp_e164, contact.phone):
            normalized = normalize_phone(phone)
            if normalized:
                await _add_suppression(db, "telefono", normalized, reason, actor_user_id)

    pending = await db.execute(
        select(OutboundMessage).where(
            OutboundMessage.company_id == company.id, OutboundMessage.status == "en_cola"
        )
    )
    for message in pending.scalars():
        message.status = "cancelado"
        message.error = "do_not_contact"

    audit_service.record(
        db, action="empresa_no_contactar", entity="company", entity_id=company.id,
        actor_user_id=actor_user_id, diff={"reason": reason},
    )
    await db.commit()


async def _add_suppression(
    db: AsyncSession, kind: str, value: str, reason: str | None, created_by: int | None
) -> None:
    existing = await db.execute(
        select(SuppressionList).where(SuppressionList.kind == kind, SuppressionList.value == value)
    )
    if existing.scalar_one_or_none() is not None:
        return
    db.add(
        SuppressionList(kind=kind, value=value, reason=reason, source="do_not_contact",
                        created_by=created_by)
    )
