"""Cola de envíos (`docs/04` §1.4, `docs/06` AF-03).

La API **nunca abre SMTP**: arma el mensaje, lo deja en `outbound_messages` y n8n
lo envía desde el correo de EMC (`AGENTS.md` regla 4). Todo envío consulta antes la
lista de exclusión (`docs/06` AF-09) y el tope diario de la cuenta.

El envío es idempotente: `idempotency_key` es único, `claim_token` identifica cada
entrega y `FOR UPDATE SKIP LOCKED` evita que dos ejecuciones de n8n envíen el mismo
mensaje dos veces.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import ProblemError
from app.modules.companies.models import Company, Contact
from app.modules.companies.repository import normalize_phone
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.settings import service as settings_service
from app.modules.settings.models import SenderAccount

STATUS_EN_COLA = "en_cola"
STATUS_ENVIANDO = "enviando"
STATUS_ENVIADO = "enviado"
STATUS_FALLIDO = "fallido"
STATUS_CANCELADO = "cancelado"
STATUS_OMITIDO = "omitido"
STATUSES = (
    STATUS_EN_COLA, STATUS_ENVIANDO, STATUS_ENVIADO,
    STATUS_FALLIDO, STATUS_CANCELADO, STATUS_OMITIDO,
)

KIND_INVITACION = "invitacion"
KIND_CONSTANCIA = "constancia"
KIND_DOCUMENTO = "documento"
KIND_NUTRICION = "nutricion"
KIND_INTERNO = "interno"
KINDS = (KIND_INVITACION, KIND_CONSTANCIA, KIND_DOCUMENTO, KIND_NUTRICION, KIND_INTERNO)

# Retroceso de reintentos en minutos (`docs/06` AF-03 paso 4).
RETRY_BACKOFF_MINUTES = (5, 15, 45)
# Máximo de entregas reclamadas antes de declarar el envío fallido.
MAX_ATTEMPTS = len(RETRY_BACKOFF_MINUTES) + 1
# Freno de la cuenta: fallos duros seguidos que la pausan (`docs/06` AF-03 paso 5).
HARD_FAILURE_LIMIT = 5
# Buzón central EMC (`docs/12` DEC-07): `From` y `Reply-To` de todo envío.
CENTRAL_MAILBOX_DEFAULT = "ventas@expoinmobiliariayconstruccion.com"


async def central_mailbox(db: AsyncSession) -> str:
    """Correo de envío configurado (`docs/03` §3.12) o el buzón de DEC-07."""
    org = (await settings_service.get_setting(db, "org.profile")) or {}
    email = org.get("email") if isinstance(org, dict) else None
    return str(email).strip() if email else CENTRAL_MAILBOX_DEFAULT


async def enqueue(
    db: AsyncSession,
    *,
    kind: str,
    to_address: str,
    subject: str,
    body: str,
    idempotency_key: str,
    company_id: int | None = None,
    contact_id: int | None = None,
    lead_id: int | None = None,
    document_id: int | None = None,
    scheduled_at: datetime | None = None,
) -> OutboundMessage | None:
    """Encola un mensaje. Devuelve `None` si la clave ya existe (nunca duplica).

    `from_address` y `reply_to` son siempre el buzón central EMC (`docs/04`
    §4.3, DEC-07): el correo del ejecutivo es dato de perfil, no destino de
    respuestas.
    """
    if kind not in KINDS:
        raise ValueError(f"kind desconocido: {kind}")
    existing = (
        await db.execute(
            select(OutboundMessage.id).where(OutboundMessage.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None

    central = await central_mailbox(db)
    message = OutboundMessage(
        company_id=company_id,
        contact_id=contact_id,
        lead_id=lead_id,
        document_id=document_id,
        kind=kind,
        to_address=to_address,
        subject=subject,
        body=body,
        from_address=central,
        reply_to=central,
        status=STATUS_EN_COLA,
        scheduled_at=scheduled_at or utc_now(),
        idempotency_key=idempotency_key,
    )
    db.add(message)
    await db.flush()
    return message


async def _contact_phones(db: AsyncSession, contact_id: int | None) -> set[str]:
    """Teléfonos del contacto en forma normalizada (`companies.normalize_phone`)."""
    if contact_id is None:
        return set()
    contact = await db.get(Contact, contact_id)
    if contact is None:
        return set()
    digits = {
        normalize_phone(contact.whatsapp_e164) or "",
        normalize_phone(contact.phone) or "",
    }
    digits.discard("")
    return digits


async def suppression_reason_for(
    db: AsyncSession,
    *,
    to_address: str,
    contact_id: int | None = None,
    company_id: int | None = None,
) -> str | None:
    """Motivo por el que no debe salir un correo: `suppression` o `do_not_contact`.

    La lista de exclusión (`docs/06` AF-09) tiene tres clases: `email`, `dominio` y
    `telefono`. Cada una se consulta contra su propio valor: un teléfono no puede
    coincidir con un correo ni con un dominio (`docs/06` AF-03 paso 2).
    """
    address = (to_address or "").strip().lower()
    domain = address.split("@")[-1] if "@" in address else None
    value_clauses: list[ColumnElement[bool]] = [SuppressionList.value == address]
    if domain:
        value_clauses.append(SuppressionList.value == domain)

    classes: list[ColumnElement[bool]] = [
        and_(SuppressionList.kind.in_(("email", "dominio")), or_(*value_clauses))
    ]
    phones = await _contact_phones(db, contact_id)
    if phones:
        classes.append(and_(SuppressionList.kind == "telefono", SuppressionList.value.in_(phones)))

    blocked = (
        await db.execute(select(SuppressionList.id).where(or_(*classes)).limit(1))
    ).scalar_one_or_none()
    if blocked is not None:
        return "suppression"

    if company_id is not None:
        company = await db.get(Company, company_id)
        if company is not None and company.do_not_contact:
            return "do_not_contact"
    return None


async def suppression_reason(db: AsyncSession, message: OutboundMessage) -> str | None:
    """Ver `suppression_reason_for`; se consulta justo antes de cada envío (`docs/06` AF-03)."""
    return await suppression_reason_for(
        db,
        to_address=message.to_address,
        contact_id=message.contact_id,
        company_id=message.company_id,
    )


async def _sent_today(db: AsyncSession, account_id: int | None) -> int:
    """Envíos de hoy de **una cuenta** (el tope diario es por cuenta, `docs/03` §3.8)."""
    day_start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    stmt = select(func.count(OutboundMessage.id)).where(
        OutboundMessage.status == STATUS_ENVIADO,
        OutboundMessage.sent_at >= day_start,
    )
    if account_id is not None:
        stmt = stmt.where(OutboundMessage.sender_account_id == account_id)
    return int((await db.execute(stmt)).scalar_one())


async def _sender_is_available(db: AsyncSession, account: SenderAccount | None) -> bool:
    """Solo reclama mensajes si hay una cuenta activa bajo su tope diario."""
    if account is None:
        return False
    if account.status != "activa":
        return False
    if account.daily_cap is None:
        return True
    return await _sent_today(db, account.id) < account.daily_cap


async def _brake_account(db: AsyncSession, account: SenderAccount, *, reason: str) -> None:
    """Freno de la cuenta (`docs/06` AF-03 paso 5): pasa a `pausada` y alerta al admin.

    `reason` es `daily_cap` (superó su tope) o `hard_failures` (5 fallos seguidos).
    El estado vuelve a `activa` cuando el administrador lo decide desde «Envíos».
    """
    if account.status != "activa":
        return
    account.status = "pausada"
    from app.modules.audit import service as audit_service
    from app.modules.notifications.service import notify_admins

    audit_service.record_system(
        db,
        action="sender_account_paused",
        entity="sender_account",
        entity_id=account.id,
        diff={"reason": reason},
    )
    await notify_admins(
        db,
        kind="cuenta_envio_pausada",
        payload={"account_id": account.id, "email": account.email, "reason": reason},
        dedup_key=f"cuenta_envio_pausada:{account.id}:{reason}:{utc_now().date().isoformat()}",
    )
    await db.commit()


async def _consecutive_failures(db: AsyncSession, account_id: int | None) -> int:
    """Fallos seguidos de la cuenta desde su último envío correcto."""
    if account_id is None:
        return 0
    last_ok = (
        await db.execute(
            select(func.max(OutboundMessage.id)).where(
                OutboundMessage.sender_account_id == account_id,
                OutboundMessage.status == STATUS_ENVIADO,
            )
        )
    ).scalar_one()
    stmt = select(func.count(OutboundMessage.id)).where(
        OutboundMessage.sender_account_id == account_id,
        OutboundMessage.status == STATUS_FALLIDO,
    )
    if last_ok is not None:
        stmt = stmt.where(OutboundMessage.id > last_ok)
    return int((await db.execute(stmt)).scalar_one())


async def _notify_send_failed(db: AsyncSession, message: OutboundMessage) -> None:
    """Aviso al ejecutivo cuando un envío se declara fallido (`docs/06` AF-03 paso 4)."""
    from app.modules.leads.models import Lead
    from app.modules.notifications.service import notify_user

    executive_id: int | None = None
    if message.lead_id is not None:
        lead = await db.get(Lead, message.lead_id)
        executive_id = lead.executive_id if lead is not None else None
    if executive_id is None and message.company_id is not None:
        company = await db.get(Company, message.company_id)
        executive_id = company.owner_executive_id if company is not None else None
    if executive_id is None:
        return
    await notify_user(
        db,
        executive_id,
        "envio_fallido",
        {
            "outbound_id": message.id,
            "company_id": message.company_id,
            "lead_id": message.lead_id,
            "to": message.to_address,
            "error": message.error,
        },
        dedup_key=f"envio_fallido:{message.id}",
    )


async def claim(db: AsyncSession, *, limit: int = 10) -> list[dict[str, Any]]:
    """Entrega mensajes `en_cola` a n8n (`docs/06` AF-03 pasos 1 y 2).

    Antes de entregar se aplica exclusión y `do_not_contact`: los que no pasan
    quedan `omitido` o `cancelado` y **no** salen del servidor.
    """
    now = utc_now()
    sender = (
        await db.execute(select(SenderAccount).order_by(SenderAccount.id).limit(1))
    ).scalar_one_or_none()
    if not await _sender_is_available(db, sender):
        if sender is not None and sender.status == "activa":
            # Superó su tope diario: frena la cuenta y avisa (`docs/06` AF-03 paso 5).
            await _brake_account(db, sender, reason="daily_cap")
        return []

    rows = (
        await db.execute(
            select(OutboundMessage)
            .where(OutboundMessage.status == STATUS_EN_COLA, OutboundMessage.scheduled_at <= now)
            .order_by(OutboundMessage.id)
            .with_for_update(skip_locked=True)
            .limit(max(limit, 1))
        )
    ).scalars().all()

    delivered: list[dict[str, Any]] = []
    for message in rows:
        reason = await suppression_reason(db, message)
        if reason == "suppression":
            message.status = STATUS_OMITIDO
            message.error = reason
            continue
        if reason == "do_not_contact":
            message.status = STATUS_CANCELADO
            message.error = reason
            continue
        message.status = STATUS_ENVIANDO
        message.claimed_at = now
        message.claim_token = secrets.token_urlsafe(24)
        message.sender_account_id = sender.id if sender is not None else None
        if sender is not None:
            message.from_address = sender.email
        message.attempts += 1
        delivered.append(
            {
                "id": message.id,
                "claim_token": message.claim_token,
                "to": message.to_address,
                "subject": message.subject,
                "body": message.body,
                "reply_to": message.reply_to,
                "sender": (
                    {"email": sender.email, "n8n_credential": sender.n8n_credential}
                    if sender is not None else None
                ),
                "document_id": message.document_id,
            }
        )
    await db.commit()
    return delivered


async def report_result(
    db: AsyncSession,
    *,
    message_id: int,
    claim_token: str,
    status: str,
    error: str | None = None,
) -> dict[str, Any]:
    """Registra el resultado del envío (`docs/06` AF-03 paso 4)."""
    message = await db.get(OutboundMessage, message_id)
    if message is None or message.claim_token != claim_token:
        return {"status": "desconocido", "next_attempt_at": None}

    if status == STATUS_ENVIADO:
        message.status = STATUS_ENVIADO
        message.sent_at = utc_now()
        message.error = None
        await _on_delivered(db, message)
        await db.commit()
        return {"status": STATUS_ENVIADO, "next_attempt_at": None}

    message.error = error or "envio_fallido"
    if message.attempts >= MAX_ATTEMPTS:
        message.status = STATUS_FALLIDO
        next_attempt = None
    else:
        message.status = STATUS_EN_COLA
        message.claim_token = None
        message.claimed_at = None
        delay = RETRY_BACKOFF_MINUTES[min(message.attempts - 1, len(RETRY_BACKOFF_MINUTES) - 1)]
        next_attempt = utc_now() + timedelta(minutes=delay)
        message.scheduled_at = next_attempt
    await db.commit()

    if message.status == STATUS_FALLIDO:
        # Fallo definitivo: aviso al ejecutivo y, si se acumulan, frena la cuenta.
        await _notify_send_failed(db, message)
        account = (
            await db.get(SenderAccount, message.sender_account_id)
            if message.sender_account_id is not None
            else None
        )
        if account is not None and await _consecutive_failures(db, account.id) >= HARD_FAILURE_LIMIT:
            await _brake_account(db, account, reason="hard_failures")
        else:
            await db.commit()
    return {"status": message.status, "next_attempt_at": next_attempt}


async def _on_delivered(db: AsyncSession, message: OutboundMessage) -> None:
    """Efectos de un envío exitoso (`docs/06` AF-03 paso 4 y AF-04).

    - Documento → `enviado` (auditoría `documento_enviado`).
    - Propuesta enviada → lead en «Propuesta enviada».
    - Invitación → `companies.invited_at` (seguimiento «invitada»).
    """
    from app.modules.audit import service as audit_service
    from app.modules.documents.models import Document

    if message.document_id is not None:
        document = await db.get(Document, message.document_id)
        if document is not None and document.status == "generado":
            document.status = "enviado"
            document.sent_at = message.sent_at
            audit_service.record_system(
                db,
                action="documento_enviado",
                entity="document",
                entity_id=document.id,
                diff={"code": document.code, "to": message.to_address},
            )
            if document.kind == "propuesta" and document.lead_id is not None:
                from app.modules.leads.models import Lead
                from app.modules.leads.service import set_stage

                lead = await db.get(Lead, document.lead_id)
                if lead is not None and lead.stage not in ("vendido", "descartado"):
                    set_stage(lead, "propuesta_enviada")

    if message.kind == KIND_INVITACION and message.company_id is not None:
        company = await db.get(Company, message.company_id)
        if company is not None and company.invited_at is None:
            company.invited_at = utc_now()


async def cancel(db: AsyncSession, message: OutboundMessage) -> OutboundMessage:
    """«Cancelar envío» de un mensaje aún `en_cola` (`docs/03` §3.8)."""
    if message.status != STATUS_EN_COLA:
        raise ProblemError(409, "conflict", reason="not_cancellable")
    message.status = STATUS_CANCELADO
    message.error = "cancelado"
    await db.flush()
    return message


def outbound_out(message: OutboundMessage) -> dict[str, Any]:
    """Fila de la cola de envíos para el panel (`docs/03` §3.8)."""
    return {
        "id": message.id,
        "kind": message.kind,
        "to_address": message.to_address,
        "subject": message.subject,
        "status": message.status,
        "scheduled_at": message.scheduled_at.isoformat() if message.scheduled_at else None,
        "sent_at": message.sent_at.isoformat() if message.sent_at else None,
        "error": message.error,
        "attempts": message.attempts,
        "company_id": message.company_id,
        "contact_id": message.contact_id,
        "lead_id": message.lead_id,
        "document_id": message.document_id,
        "reply_to": message.reply_to,
    }


async def notify_outbound_ready(db: AsyncSession) -> None:
    """Avisa a n8n con el webhook `outbound-ready` (`docs/06` AF-01 paso 10).

    Mejor esfuerzo: si n8n no responde, la ejecución programada de
    `dispatch_outbound` recoge la cola igual (nada depende del webhook).
    """
    settings = get_settings()
    if not settings.n8n_webhook_base_url:
        return
    pending = (
        await db.execute(
            select(func.count()).select_from(OutboundMessage).where(
                OutboundMessage.status == STATUS_EN_COLA
            )
        )
    ).scalar_one()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"{settings.n8n_webhook_base_url}/webhook/outbound-ready",
                headers={"X-Webhook-Secret": settings.n8n_webhook_secret},
                json={"count": int(pending)},
            )
    except httpx.HTTPError:
        return
