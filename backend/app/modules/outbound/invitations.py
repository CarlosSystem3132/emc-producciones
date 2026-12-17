"""Invitaciones automáticas o manuales (`docs/06` AF-04, `docs/03` §3.8).

Reglas idénticas en ambos modos: solo empresas **elegibles**, texto plano de la
plantilla publicada `invitacion` (sin adjuntos ni píxel) con la frase de baja
(`docs/06` AF-03 paso 3), lote, separación de `invitations.sending` y lista de
exclusión. El envío lo hace n8n (AF-03) sobre la cola `outbound_messages`; con el
envío exitoso la empresa queda en seguimiento «invitada» (`companies.invited_at`).

La plantilla se rechaza con `template_not_published` si no hay versión publicada:
sin plantilla no hay contenido que enviar.
"""

from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.companies.models import Company, Contact
from app.modules.documents import context as doc_context
from app.modules.documents import templating
from app.modules.leads.models import Activity, Lead
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.settings import service as settings_service
from app.modules.templates.models import Template, TemplateVersion
from app.modules.users.models import ExecutiveProfile, User

#: Motivos por los que una empresa no se invita (se informan al usuario).
MOTIVO_SIN_CORREO = "sin_correo"
MOTIVO_NO_CONTACTAR = "no_contactar"
MOTIVO_EXCLUIDA = "excluida"
MOTIVO_YA_INVITADA = "ya_invitada"
MOTIVO_CON_OPORTUNIDAD = "con_oportunidad"
MOTIVO_CON_ACTIVIDAD = "con_actividad"
MOTIVO_NO_ELEGIBLE = "no_elegible"
MOTIVO_FUERA_DE_CARTERA = "fuera_de_cartera"
MOTIVO_SIN_PLANTILLA = "sin_plantilla"
MOTIVO_SIN_EJECUTIVO = "sin_ejecutivo"
MOTIVO_EN_ESPERA = "en_espera"

FRASE_BAJA_DEFAULT = "Si no desea recibir más información, responda con la palabra NO ENVIAR."


async def _invitation_template(db: AsyncSession) -> tuple[Template, TemplateVersion] | None:
    template = (
        await db.execute(
            select(Template).where(
                Template.kind == "invitacion",
                Template.status == "activa",
                Template.current_version_id.is_not(None),
            )
        )
    ).scalars().first()
    if template is None:
        return None
    version = await db.get(TemplateVersion, template.current_version_id)
    if version is None:
        return None
    return template, version


async def _primary_contact(db: AsyncSession, company: Company) -> Contact | None:
    rows = (
        await db.execute(
            select(Contact)
            .where(Contact.company_id == company.id)
            .order_by(Contact.is_primary.desc(), Contact.id)
        )
    ).scalars().all()
    for contact in rows:
        if contact.email and contact.email_valid:
            return contact
    return rows[0] if rows else None


async def ineligibility_reason(db: AsyncSession, company: Company) -> str | None:
    """`None` si la empresa es elegible (`docs/06` AF-04); si no, el motivo."""
    if company.status != "prospecto":
        return MOTIVO_NO_ELEGIBLE
    if company.do_not_contact:
        return MOTIVO_NO_CONTACTAR
    if company.invited_at is not None:
        return MOTIVO_YA_INVITADA

    invited = await db.execute(
        select(OutboundMessage.id).where(
            OutboundMessage.company_id == company.id,
            OutboundMessage.kind == outbound_service.KIND_INVITACION,
        ).limit(1)
    )
    if invited.scalar_one_or_none() is not None:
        return MOTIVO_YA_INVITADA

    has_lead = await db.execute(select(exists().where(Lead.company_id == company.id)))
    if has_lead.scalar_one():
        return MOTIVO_CON_OPORTUNIDAD
    has_activity = await db.execute(select(exists().where(Activity.company_id == company.id)))
    if has_activity.scalar_one():
        return MOTIVO_CON_ACTIVIDAD

    contact = await _primary_contact(db, company)
    address = (contact.email if contact else None) or None
    if not address:
        return MOTIVO_SIN_CORREO

    domain = address.split("@")[-1].lower()
    blocked = await db.execute(
        select(SuppressionList.id)
        .where(
            SuppressionList.kind.in_(("email", "dominio")),
            SuppressionList.value.in_((address.lower(), domain)),
        )
        .limit(1)
    )
    if blocked.scalar_one_or_none() is not None:
        return MOTIVO_EXCLUIDA
    return None


async def _render_invitation(
    db: AsyncSession,
    *,
    company: Company,
    contact: Contact | None,
    executive: User | None,
    profile: Any,
) -> tuple[str, str]:
    """Asunto y texto plano de la invitación con la frase de baja (AF-03 paso 3)."""
    found = await _invitation_template(db)
    if found is None:
        raise ProblemError(422, "template_not_published", template="invitacion")
    _template, version = found

    organization = await doc_context.organization_context(db)
    event = await doc_context.event_context(db)
    rubro = await doc_context.rubro_name(db, company.rubro_id)
    data = {
        **organization,
        "evento": event,
        **doc_context.company_context(company, contact, rubro_name=rubro),
        **doc_context.executive_context(executive, profile),
    }
    body_template = templating.normalize_plain_text(version.body) or ""
    subject = templating.render_string(version.subject or "", data, autoescape=False)
    body = templating.render_string(body_template, data, autoescape=False)

    legal = (await settings_service.get_setting(db, "legal.texts")) or {}
    phrase = str(legal.get("frase_baja_invitaciones") or FRASE_BAJA_DEFAULT)
    if phrase and phrase not in body:
        body = f"{body.rstrip()}\n\n{phrase}"
    return subject, body


async def _schedule_window(db: AsyncSession, index: int):
    """Separación aleatoria entre envíos (`invitations.sending.interval_minutes`)."""
    sending = (await settings_service.get_setting(db, "invitations.sending")) or {}
    interval = sending.get("interval_minutes") or [20, 40]
    low, high = int(interval[0]), int(interval[1])
    return utc_now() + timedelta(minutes=random.randint(low, high) * max(index, 0))


async def enqueue_invitation(
    db: AsyncSession,
    *,
    company: Company,
    contact: Contact | None,
    executive: User | None,
    profile: Any,
    index: int,
) -> OutboundMessage | None:
    """Encola la invitación de una empresa elegible (clave `invitacion:{empresa}`)."""
    subject, body = await _render_invitation(
        db, company=company, contact=contact, executive=executive, profile=profile
    )
    executive_email = (
        getattr(profile, "public_email", None) or getattr(executive, "email", None) or None
    )
    return await outbound_service.enqueue(
        db,
        kind=outbound_service.KIND_INVITACION,
        to_address=str((contact.email if contact else "") or ""),
        subject=subject,
        body=body,
        idempotency_key=f"invitacion:{company.id}",
        company_id=company.id,
        contact_id=contact.id if contact is not None else None,
        reply_to=str(executive_email) if executive_email else None,
        scheduled_at=await _schedule_window(db, index),
    )


async def _executive_of(db: AsyncSession, company: Company) -> tuple[User | None, Any]:
    if company.owner_executive_id is None:
        return None, None
    user = await db.get(User, company.owner_executive_id)
    profile = await db.get(ExecutiveProfile, user.id) if user is not None else None
    return user, profile


async def invite_company(
    db: AsyncSession,
    *,
    company: Company,
    index: int = 0,
    fallback_user: User | None = None,
) -> tuple[OutboundMessage | None, str | None]:
    """Encola la invitación inicial de una empresa elegible (`docs/06` AF-04).

    Devuelve `(mensaje, motivo)`: cuando `motivo` no es `None` la empresa no se
    invitó y el motivo indica por qué. Lo usan la importación (`docs/03` §3.2.1)
    y «Invitar» (`docs/03` §3.8) para aplicar exactamente las mismas reglas.
    """
    motivo = await ineligibility_reason(db, company)
    if motivo is not None:
        return None, motivo
    contact = await _primary_contact(db, company)
    executive, profile = await _executive_of(db, company)
    if executive is None and fallback_user is not None:
        executive, profile = fallback_user, await db.get(ExecutiveProfile, fallback_user.id)
    if executive is None:
        return None, MOTIVO_SIN_EJECUTIVO
    message = await enqueue_invitation(
        db, company=company, contact=contact, executive=executive, profile=profile, index=index
    )
    return message, (MOTIVO_YA_INVITADA if message is None else None)


async def invite_companies(
    db: AsyncSession,
    *,
    user: User,
    company_ids: list[int],
) -> dict[str, Any]:
    """«Invitar» sobre una selección (`docs/03` §3.8, modo manual)."""
    invited = 0
    skipped: list[dict[str, Any]] = []
    for index, company_id in enumerate(company_ids):
        company = await scope.get_company(db, user, company_id)
        if company is None:
            skipped.append({"company_id": company_id, "motivo": MOTIVO_FUERA_DE_CARTERA})
            continue
        message, motivo = await invite_company(db, company=company, index=index, fallback_user=user)
        if message is None:
            skipped.append({"company_id": company_id, "motivo": motivo})
            continue
        invited += 1
    await db.commit()
    await outbound_service.notify_outbound_ready(db)
    return {"invitadas": invited, "omitidas": skipped}


async def schedule_automatic(db: AsyncSession, *, limit: int | None = None) -> int:
    """Invitaciones automáticas del `tick` (`docs/06` AF-02 y AF-04)."""
    mode = str((await settings_service.get_setting(db, "invitations.mode")) or "manual")
    if mode != "automatico":
        return 0

    sending = (await settings_service.get_setting(db, "invitations.sending")) or {}
    batch = sending.get("batch") or [8, 12]
    max_batch = limit if limit is not None else int(batch[-1])
    wait_hours = int(await settings_service.get_numeric_setting(db, "invitations.wait_hours", 24))
    cutoff = utc_now() - timedelta(hours=wait_hours)

    found = await _invitation_template(db)
    if found is None:
        return 0

    candidates = (
        await db.execute(
            select(Company)
            .where(
                Company.status == "prospecto",
                Company.do_not_contact.is_(False),
                Company.invited_at.is_(None),
                Company.created_at <= cutoff,
            )
            .order_by(Company.id)
            .limit(max_batch * 3)
        )
    ).scalars().all()

    scheduled = 0
    for company in candidates:
        if scheduled >= max_batch:
            break
        motivo = await ineligibility_reason(db, company)
        if motivo is not None:
            continue
        contact = await _primary_contact(db, company)
        executive, profile = await _executive_of(db, company)
        message = await enqueue_invitation(
            db, company=company, contact=contact, executive=executive, profile=profile, index=scheduled
        )
        if message is not None:
            scheduled += 1
    return scheduled
