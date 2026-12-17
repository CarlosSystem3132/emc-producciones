"""Reglas de negocio del módulo `inbound`: correo entrante (`docs/06` AF-03B).

Principios (`AGENTS.md` regla 4): n8n solo transporta el correo; la API decide
la correlación. El cuerpo y las cabeceras llegan de Internet y son **dato no
confiable**: se sanean antes de persistir y nunca se ejecutan como plantilla.

Correlación (`docs/04` §4.3), siempre determinista y sin conjeturas:

1. `In-Reply-To`/`References` que referencian un envío saliente nuestro
   (`emc-outbound-{id}`) y cuyo destinatario coincide con el remitente.
2. Dirección exacta del remitente → contacto → empresa, y el último mensaje
   salido hacia esa dirección como mensaje original.

Con un único resultado confiable la fila queda `correlacionado` y se vincula al
lead y al ejecutivo propietario; en cualquier otro caso queda `revision` y se
notifica a administración (EMC-012 y EMC-013). Un `message_id` repetido se
responde como `duplicado` sin crear filas ni repetir efectos.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company, Contact
from app.modules.inbound.models import (
    INBOUND_CORRELACIONADO,
    INBOUND_PROCESADO,
    INBOUND_REVISION,
    InboundMessage,
)
from app.modules.leads.models import Activity, Lead
from app.modules.notifications.service import notify_admins, notify_user
from app.modules.outbound.models import OutboundMessage
from app.modules.users.models import User

#: Identificador que el transporte puede fijar en el `Message-ID` de salida.
OUTBOUND_REF_RE = re.compile(r"emc-outbound-(\d+)", re.IGNORECASE)

#: Control characters que no aportan texto plano legible.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

MAX_SUBJECT = 300
MAX_BODY = 20_000
MAX_HEADERS = 4_000


def _clean(value: str | None, limit: int) -> str:
    """Sanea texto no confiable: sin caracteres de control y acotado."""
    text = _CONTROL_RE.sub("", value or "")
    return text.strip()[:limit]


def _normalize_address(value: str) -> str:
    return _clean(value, 254).lower()


def reference_outbound_ids(*headers: str | None) -> list[int]:
    """Ids de envíos salientes citados en `In-Reply-To`/`References`."""
    found: list[int] = []
    for header in headers:
        for match in OUTBOUND_REF_RE.finditer(header or ""):
            value = int(match.group(1))
            if value not in found:
                found.append(value)
    return found


async def _original_outbound(
    db: AsyncSession, *, from_address: str, ref_ids: list[int]
) -> OutboundMessage | None:
    """El mensaje saliente al que responde el remitente (AF-03B paso 3)."""
    for outbound_id in ref_ids:
        message = await db.get(OutboundMessage, outbound_id)
        # El remitente debe ser el destinatario original: las cabeceras no son
        # confiables y una referencia citada no basta para correlacionar.
        if message is not None and _normalize_address(message.to_address) == from_address:
            return message
    rows = (
        await db.execute(
            select(OutboundMessage)
            .where(
                OutboundMessage.status == "enviado",
                func.lower(OutboundMessage.to_address) == from_address,
            )
            .order_by(OutboundMessage.id.desc())
            .limit(1)
        )
    ).scalars().all()
    return rows[0] if rows else None


async def _contact_by_email(db: AsyncSession, address: str) -> list[Contact]:
    return list(
        (
            await db.execute(
                select(Contact).where(func.lower(Contact.email) == address)
            )
        ).scalars().all()
    )


async def _single_open_lead(db: AsyncSession, company_id: int) -> Lead | None:
    rows = (
        await db.execute(
            select(Lead)
            .where(Lead.company_id == company_id, Lead.stage.not_in(("vendido", "descartado")))
            .order_by(Lead.id)
            .limit(2)
        )
    ).scalars().all()
    return rows[0] if len(rows) == 1 else None


async def correlate(
    db: AsyncSession, *, from_address: str, ref_ids: list[int]
) -> tuple[Company | None, Contact | None, Lead | None, int | None]:
    """Devuelve `(empresa, contacto, lead, ejecutivo)` o `(None, …)` si no hay
    un único resultado confiable (`docs/04` §4.3)."""
    original = await _original_outbound(db, from_address=from_address, ref_ids=ref_ids)
    if original is not None and original.company_id is not None:
        company = await db.get(Company, original.company_id)
        if company is not None:
            contact = await db.get(Contact, original.contact_id) if original.contact_id else None
            lead = await db.get(Lead, original.lead_id) if original.lead_id else None
            if lead is None:
                lead = await _single_open_lead(db, company.id)
            executive_id = (
                lead.executive_id if lead is not None else company.owner_executive_id
            )
            return company, contact, lead, executive_id

    contacts = await _contact_by_email(db, from_address)
    companies: dict[int, Company] = {}
    for contact in contacts:
        company = await db.get(Company, contact.company_id)
        if company is not None:
            companies[company.id] = company
    if len(companies) != 1:
        return None, None, None, None

    company = next(iter(companies.values()))
    contact = contacts[0] if len(contacts) == 1 else None
    lead = await _single_open_lead(db, company.id)
    executive_id = lead.executive_id if lead is not None else company.owner_executive_id
    return company, contact, lead, executive_id


async def ingest_message(
    db: AsyncSession,
    *,
    message_id: str,
    in_reply_to: str | None,
    references: str | None,
    from_address: str,
    to_address: str,
    subject: str,
    body_text: str,
) -> dict[str, Any]:
    """AF-03B: ingresa un correo entrante de forma idempotente por `message_id`."""
    message_id = _clean(message_id, 254)
    if not message_id or "@" not in message_id:
        raise ProblemError(422, "invalid_message_id")
    sender = _normalize_address(from_address)

    existing = (
        await db.execute(select(InboundMessage).where(InboundMessage.message_id == message_id))
    ).scalar_one_or_none()
    if existing is not None:
        # Repetición del mismo correo: sin filas nuevas, sin actividades ni
        # notificaciones repetidas (`docs/06` AF-03B paso 5).
        return {
            "status": "duplicado",
            "company_id": existing.company_id,
            "lead_id": existing.lead_id,
            "executive_id": existing.assigned_executive_id,
        }

    ref_ids = reference_outbound_ids(in_reply_to, references)
    company, contact, lead, executive_id = await correlate(
        db, from_address=sender, ref_ids=ref_ids
    )

    row = InboundMessage(
        message_id=message_id,
        in_reply_to=_clean(in_reply_to, MAX_HEADERS) or None,
        references_header=_clean(references, MAX_HEADERS) or None,
        from_address=sender or _clean(from_address, 254),
        to_address=_normalize_address(to_address) or _clean(to_address, 254),
        subject=_clean(subject, MAX_SUBJECT) or "(sin asunto)",
        body_text=_clean(body_text, MAX_BODY),
        received_at=utc_now(),
        company_id=company.id if company is not None else None,
        contact_id=contact.id if contact is not None else None,
        lead_id=lead.id if lead is not None else None,
        assigned_executive_id=executive_id,
        status=INBOUND_CORRELACIONADO if company is not None else INBOUND_REVISION,
    )
    db.add(row)
    await db.flush()

    payload = {
        "inbound_id": row.id,
        "company_id": row.company_id,
        "lead_id": row.lead_id,
        "from": row.from_address,
        "subject": row.subject,
    }
    if company is not None:
        db.add(
            Activity(
                lead_id=row.lead_id,
                company_id=company.id,
                user_id=None,
                type="correo",
                summary=f"Correo entrante recibido: {row.subject}",
                occurred_at=row.received_at,
            )
        )
        audit_service.record_system(
            db,
            action="correo_entrante_correlacionado",
            entity="inbound_message",
            entity_id=row.id,
            diff={"company_id": company.id, "lead_id": row.lead_id, "from": row.from_address},
        )
        if executive_id is not None:
            await notify_user(
                db, executive_id, "correo_entrante", payload, dedup_key=f"inbound:{row.id}:exec"
            )
        await notify_admins(
            db, "correo_entrante", payload, dedup_key=f"inbound:{row.id}:admin"
        )
    else:
        await notify_admins(
            db, "correo_entrante_revision", payload, dedup_key=f"inbound:{row.id}:revision"
        )

    return {
        "status": row.status,
        "company_id": row.company_id,
        "lead_id": row.lead_id,
        "executive_id": row.assigned_executive_id,
    }


async def resolve_message(
    db: AsyncSession,
    *,
    user: User,
    inbound_id: int,
    company_id: int,
    lead_id: int | None = None,
) -> InboundMessage:
    """Correlación manual administrativa (`docs/03` §3.8 «Resolver»)."""
    row = await db.get(InboundMessage, inbound_id)
    if row is None:
        raise ProblemError(404, "inbound_not_found")
    company = await db.get(Company, company_id)
    if company is None:
        raise ProblemError(422, "company_not_found")
    lead: Lead | None = None
    if lead_id is not None:
        lead = await db.get(Lead, lead_id)
        if lead is None or lead.company_id != company.id:
            raise ProblemError(422, "lead_company_mismatch")

    row.company_id = company.id
    row.lead_id = lead.id if lead is not None else row.lead_id
    row.assigned_executive_id = (
        lead.executive_id if lead is not None else company.owner_executive_id
    )
    row.status = INBOUND_PROCESADO
    row.processed_at = utc_now()

    if row.assigned_executive_id is not None:
        await notify_user(
            db,
            row.assigned_executive_id,
            "correo_entrante",
            {
                "inbound_id": row.id,
                "company_id": row.company_id,
                "lead_id": row.lead_id,
                "from": row.from_address,
                "subject": row.subject,
            },
            dedup_key=f"inbound:{row.id}:exec",
        )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="correo_entrante_correlacionado",
        entity="inbound_message",
        entity_id=row.id,
        diff={"company_id": row.company_id, "lead_id": row.lead_id, "manual": True},
    )
    return row
