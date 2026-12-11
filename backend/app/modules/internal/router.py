"""API interna para n8n `/v1/internal/*` (`docs/04` §6.5).

Todas las rutas exigen `X-Internal-Key` (401 sin ella o con clave incorrecta).
Son idempotentes y **registran una fila en `automation_runs`** en cada llamada:
con ese latido la API detecta que n8n se detuvo (`docs/06` §3.1).

Reglas (`AGENTS.md` regla 4): n8n orquesta, la API decide. Estos routers son
delgados: no hay reglas de negocio aquí, solo delegar y registrar.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import select, update

from app.core import business_hours
from app.core.clock import utc_now
from app.core.deps import DbSession, require_internal_key
from app.modules.auth import service as auth_service
from app.modules.chat import service as chat_service
from app.modules.dashboard import service as dashboard_service
from app.modules.documents import service as documents_service
from app.modules.internal import service as internal_service
from app.modules.leads.models import Lead
from app.modules.notifications.service import notify_admins, notify_user
from app.modules.outbound import invitations as invitations_service
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage
from app.modules.settings.service import get_numeric_setting, get_setting
from app.modules.stands import service as stands_service

router = APIRouter(
    prefix="/v1/internal",
    tags=["interna"],
    dependencies=[Depends(require_internal_key)],
)

# Un reclamo sin resultado tras este tiempo vuelve a la cola (`docs/06` AF-02).
STALE_CLAIM_MINUTES = 10
# Bloqueo con este tiempo o más transcurrido → aviso «Stand por expirar».
EXPIRING_ALERT_MINUTES = 20


class OutboundClaimRequest(BaseModel):
    limit: int = 10


class OutboundResultRequest(BaseModel):
    claim_token: str
    status: str
    error: str | None = None


class SystemAlertRequest(BaseModel):
    workflow: str
    message: str


async def _record(db: DbSession, workflow: str, processed: int, detail: Any = None) -> None:
    await internal_service.record_automation_run(
        db, workflow=workflow, processed=processed, detail=detail
    )


@router.post("/outbound/claim")
async def outbound_claim(body: OutboundClaimRequest, db: DbSession) -> list[dict[str, Any]]:
    """Entrega mensajes en cola (`docs/06` AF-03)."""
    delivered = await outbound_service.claim(db, limit=body.limit)
    await _record(db, "dispatch_outbound", len(delivered))
    return delivered


@router.post("/outbound/{outbound_id}/result")
async def outbound_result(
    outbound_id: int, body: OutboundResultRequest, db: DbSession
) -> dict[str, Any]:
    """Resultado del envío (`docs/06` AF-03 paso 4)."""
    result = await outbound_service.report_result(
        db,
        message_id=outbound_id,
        claim_token=body.claim_token,
        status=body.status,
        error=body.error,
    )
    await _record(db, "dispatch_outbound", 1, detail={"message": outbound_id, "status": body.status})
    return result


@router.get("/documents/{document_id}/pdf", response_class=Response)
async def document_pdf(document_id: int, claim_token: str, db: DbSession) -> Response:
    """PDF del documento asociado a un reclamo (`docs/06` AF-03 paso 3).

    El `claim_token` limita la descarga al envío que se está entregando: sin un
    reclamo vigente que referencie el documento no se entrega nada.
    """
    linked = (
        await db.execute(
            select(OutboundMessage.id).where(
                OutboundMessage.document_id == document_id,
                OutboundMessage.claim_token == claim_token,
                OutboundMessage.status == outbound_service.STATUS_ENVIANDO,
            )
        )
    ).scalar_one_or_none()
    if linked is None:
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    payload = await documents_service.render_pdf(db, document_id)
    await _record(db, "dispatch_outbound", 1, detail={"document": document_id})
    return Response(content=payload, media_type="application/pdf")


@router.post("/tick")
async def tick(db: DbSession) -> dict[str, Any]:
    """Tareas programadas cada 5 minutos (`docs/06` AF-02).

    **La corrección no depende de n8n:** los bloqueos vencidos se exponen como
    Disponibles en toda lectura (`docs/02` §3); aquí solo se persiste el efecto
    (evento, alerta y correo N1).
    """
    released = await stands_service.release_expired_holds(db)
    expiring = await _alert_expiring_holds(db)
    pending_contact = await _alert_leads_without_first_contact(db)
    invitations = await invitations_service.schedule_automatic(db)
    requeued = await _requeue_stale_claims(db)
    health_problems = await _check_automation_health(db)
    await _record(
        db,
        "tick",
        released + expiring + pending_contact + invitations + requeued,
        detail={
            "released": released,
            "expiring": expiring,
            "leads_without_contact": pending_contact,
            "invitations_scheduled": invitations,
            "requeued": requeued,
            "health": health_problems,
        },
    )
    return {
        "released": released,
        "alerts": expiring + pending_contact,
        "invitations_scheduled": invitations,
        "requeued": requeued,
        "health": "error" if health_problems else "ok",
    }


async def _check_automation_health(db: DbSession) -> list[dict[str, Any]]:
    """Tarea «Salud» de `tick` (`docs/06` AF-02): alerta de sistema si algo falla."""
    report = await internal_service.automation_health(db)
    problems = report["problems"]
    for problem in problems:
        await notify_admins(
            db,
            kind="alerta_sistema",
            payload={"workflow": "tick", "check": problem["check"], "detail": problem["detail"]},
            dedup_key=f"salud:{problem['check']}:{utc_now().date().isoformat()}",
        )
    return problems


@router.post("/alerts/system")
async def system_alert(body: SystemAlertRequest, db: DbSession) -> dict[str, int]:
    """Alerta de sistema desde el Error Trigger de n8n (`docs/06` §3)."""
    created = await notify_admins(
        db,
        kind="alerta_sistema",
        payload={"workflow": body.workflow, "message": body.message},
        dedup_key=f"alerta_sistema:{body.workflow}:{body.message}",
    )
    await _record(db, "error_notify", created, detail={"workflow": body.workflow})
    return {"created": created}


@router.post("/daily")
async def daily(db: DbSession) -> dict[str, Any]:
    """Tareas programadas diarias (`docs/06` AF-02).

    **La alerta de respaldo antiguo no se implementa:** el dueño decidió que el
    respaldo se realiza de manera manual desde el panel (`docs/09` §17).
    """
    alerts = await _alert_inactive_items(db)
    cleaned = await _cleanup_expired(db)
    await _record(
        db,
        "daily",
        alerts,
        detail={"inactive_alerts": alerts, "cleaned": cleaned},
    )
    return {"alerts": alerts, "cleaned": cleaned}


async def _alert_inactive_items(db: DbSession) -> int:
    """«Sin actividad»: oportunidad abierta o reserva inactiva (`docs/06` AF-02).

    La inactividad de la reserva se mide sobre su lead (`dashboard.inactive_items`).
    El aviso va al ejecutivo y al administrador, deduplicado por día y lead.
    """
    inactive = await dashboard_service.inactive_items(db, limit=None)
    created = 0
    today = utc_now().date().isoformat()
    for item in inactive["items"]:
        payload = {
            "lead": item["lead_code"],
            "company": item["company"],
            "days": inactive["days"],
        }
        dedup_key = f"sin_actividad:{item['lead_id']}:{today}"
        if item["executive_id"] is not None:
            created += await notify_user(
                db,
                user_id=item["executive_id"],
                kind="sin_actividad",
                payload=payload,
                dedup_key=dedup_key,
            )
        created += await notify_admins(
            db, kind="sin_actividad", payload=payload, dedup_key=dedup_key
        )
    return created


async def _cleanup_expired(db: DbSession) -> dict[str, int]:
    """Limpieza diaria (`docs/06` AF-02): tokens vencidos y sesiones de chat antiguas.

    Los enlaces firmados no se guardan (se emiten con vencimiento, `files`),
    así que no hay nada que purgar de ellos.
    """
    tokens = await auth_service.purge_expired_tokens(db)
    chat_sessions = await chat_service.purge_old_sessions(db)
    return {"tokens": tokens, "chat_sessions": chat_sessions}


async def _alert_expiring_holds(db: DbSession) -> int:
    """«Stand por expirar»: bloqueo con 20 minutos o más, una sola vez por bloqueo.

    Llega al ejecutivo del lead y al administrador (`docs/03` §3.1 y §4.5).
    """
    rows = await stands_service.holds_expiring(db, minutes=EXPIRING_ALERT_MINUTES)
    created = 0
    for stand, lead in rows:
        if lead is None or lead.executive_id is None:
            continue
        payload = {"stand": stand.code, "lead": lead.code}
        created += await notify_user(
            db,
            user_id=lead.executive_id,
            kind="bloqueo_por_expirar",
            payload=payload,
            dedup_key=f"bloqueo_por_expirar:{lead.id}:{stand.id}",
        )
        created += await notify_admins(
            db,
            kind="bloqueo_por_expirar",
            payload=payload,
            dedup_key=f"bloqueo_por_expirar:{lead.id}:{stand.id}",
        )
    return created


async def _alert_leads_without_first_contact(db: DbSession) -> int:
    """«Lead sin primer contacto» tras `alerts.new_lead_hours` **laborales** (`docs/06` AF-02).

    El calendario es `business.hours` (`docs/03` §3.12); el aviso va al ejecutivo
    y al administrador.
    """
    hours = int(await get_numeric_setting(db, "alerts.new_lead_hours", 4))
    schedule = business_hours.parse_schedule(await get_setting(db, "business.hours"))
    tz = business_hours.timezone_or_utc(await get_setting(db, "business.timezone"))
    now = utc_now()

    # Superconjunto seguro: las horas laborales nunca superan a las de reloj.
    candidates = (
        await db.execute(
            select(Lead).where(
                Lead.stage == "nuevo",
                Lead.first_contact_at.is_(None),
                Lead.last_activity_at <= now - timedelta(hours=hours),
            )
        )
    ).scalars().all()

    created = 0
    for lead in candidates:
        limit = business_hours.add_business_hours(
            lead.last_activity_at, hours, schedule=schedule, tz=tz
        )
        if now < limit:
            continue
        if lead.executive_id is not None:
            created += await notify_user(
                db,
                user_id=lead.executive_id,
                kind="lead_sin_primer_contacto",
                payload={"lead": lead.code},
                dedup_key=f"lead_sin_primer_contacto:{lead.id}",
            )
        created += await notify_admins(
            db,
            kind="lead_sin_primer_contacto",
            payload={"lead": lead.code},
            dedup_key=f"lead_sin_primer_contacto:{lead.id}",
        )
    return created


async def _requeue_stale_claims(db: DbSession) -> int:
    """Reposición: `enviando` sin resultado tras 10 minutos vuelve a `en_cola`."""
    result = await db.execute(
        update(OutboundMessage)
        .where(
            OutboundMessage.status == outbound_service.STATUS_ENVIANDO,
            OutboundMessage.claimed_at.is_not(None),
            OutboundMessage.claimed_at <= utc_now() - timedelta(minutes=STALE_CLAIM_MINUTES),
        )
        .values(status=outbound_service.STATUS_EN_COLA, claim_token=None, claimed_at=None)
        .returning(OutboundMessage.id)
    )
    return len(result.scalars().all())
