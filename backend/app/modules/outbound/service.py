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
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ProblemError
from app.modules.companies.models import Company
from app.modules.internal.models import AutomationRun
from app.modules.outbound.models import OutboundMessage, SuppressionList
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


def _now() -> datetime:
    return datetime.now(UTC)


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
    reply_to: str | None = None,
    scheduled_at: datetime | None = None,
) -> OutboundMessage | None:
    """Encola un mensaje. Devuelve `None` si la clave ya existe (nunca duplica)."""
    if kind not in KINDS:
        raise ValueError(f"kind desconocido: {kind}")
    existing = (
        await db.execute(
            select(OutboundMessage.id).where(OutboundMessage.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None

    message = OutboundMessage(
        company_id=company_id,
        contact_id=contact_id,
        lead_id=lead_id,
        document_id=document_id,
        kind=kind,
        to_address=to_address,
        subject=subject,
        body=body,
        reply_to=reply_to,
        status=STATUS_EN_COLA,
        scheduled_at=scheduled_at or _now(),
        idempotency_key=idempotency_key,
    )
    db.add(message)
    await db.flush()
    return message


async def suppression_reason_for(
    db: AsyncSession,
    *,
    to_address: str,
    contact_id: int | None = None,
    company_id: int | None = None,
) -> str | None:
    """Motivo por el que no debe salir un correo: `suppression` o `do_not_contact`."""
    address = (to_address or "").strip().lower()
    domain = address.split("@")[-1] if "@" in address else None
    clauses = [SuppressionList.value == address]
    if domain:
        clauses.append(SuppressionList.value == domain)
    if contact_id is not None:
        clauses.append(SuppressionList.kind == "telefono")

    blocked = (
        await db.execute(
            select(SuppressionList.id)
            .where(SuppressionList.kind.in_(("email", "dominio")), or_(*clauses))
            .limit(1)
        )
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


async def _sender_is_available(db: AsyncSession, account: SenderAccount | None) -> bool:
    """Solo reclama mensajes si hay una cuenta activa bajo su tope diario."""
    if account is None:
        return False
    if account.status != "activa":
        return False
    if account.daily_cap is None:
        return True
    sent_today = (
        await db.execute(
            select(func.count(OutboundMessage.id)).where(
                OutboundMessage.status == STATUS_ENVIADO,
                OutboundMessage.sent_at >= _now().replace(hour=0, minute=0, second=0, microsecond=0),
            )
        )
    ).scalar_one()
    return sent_today < account.daily_cap


async def claim(db: AsyncSession, *, limit: int = 10) -> list[dict[str, Any]]:
    """Entrega mensajes `en_cola` a n8n (`docs/06` AF-03 pasos 1 y 2).

    Antes de entregar se aplica exclusión y `do_not_contact`: los que no pasan
    quedan `omitido` o `cancelado` y **no** salen del servidor.
    """
    now = _now()
    sender = (
        await db.execute(select(SenderAccount).order_by(SenderAccount.id).limit(1))
    ).scalar_one_or_none()
    if not await _sender_is_available(db, sender):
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
        message.sent_at = _now()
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
        next_attempt = _now() + timedelta(minutes=delay)
        message.scheduled_at = next_attempt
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
            company.invited_at = _now()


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


async def record_automation_run(
    db: AsyncSession, *, workflow: str, status: str, processed: int = 0, detail: Any = None
) -> None:
    """Latido de n8n (`docs/06` §3.1): con esto la API detecta que n8n se detuvo."""
    db.add(
        AutomationRun(workflow=workflow, status=status, processed=processed, detail=detail, created_at=_now())
    )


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
