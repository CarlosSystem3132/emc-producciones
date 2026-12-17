"""Tareas programadas del backend: `tick` y `daily` (`docs/06` AF-02, `docs/09`).

**Northflank Cron dispara estas rutinas** llamando a
`/v1/internal/automation/tick` (cada minuto) y `/v1/internal/automation/daily`
(08:00, de lunes a sábado); el proceso web no programa nada (`docs/12` DEC-12).
Los routers son delgados y delegan aquí (`AGENTS.md` regla 4), de modo que hay una
única implementación, reusable desde las pruebas y del diagnóstico manual.

El seguimiento y los estados **no dependen de n8n**: la corrección de los
bloqueos vencidos se evalúa por marca de tiempo en cada lectura (`docs/02` §3)
y estas tareas solo persisten el efecto (evento, alerta y correo N1), de modo que
funcionan aunque n8n esté caído (`docs/06` AF-02 «Fallos»).

Ninguna función confirma la sesión: quien llama decide cuándo hacer `commit`,
de modo que una ejecución es una sola transacción.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import business_hours
from app.core.clock import utc_now
from app.modules.auth import service as auth_service
from app.modules.chat import service as chat_service
from app.modules.dashboard import service as dashboard_service
from app.modules.internal import service as internal_service
from app.modules.leads.models import Lead
from app.modules.notifications.service import notify_admins, notify_user
from app.modules.outbound import invitations as invitations_service
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage
from app.modules.settings.service import get_numeric_setting, get_setting
from app.modules.stands import service as stands_service

#: Un reclamo sin resultado tras este tiempo vuelve a la cola (`docs/06` AF-02).
STALE_CLAIM_MINUTES = 10

#: Aviso previo por defecto cuando el administrador no configuró el parámetro
#: (`docs/12` §7: `hold.warning_minutes` y `negotiation.warning_minutes`).
DEFAULT_WARNING_MINUTES = 10


async def run_tick(db: AsyncSession) -> dict[str, Any]:
    """Tareas programadas cada minuto (`docs/06` AF-02, contrato en `docs/04` §6.5).

    **La corrección no depende de n8n:** los bloqueos vencidos se exponen como
    Disponibles en toda lectura (`docs/02` §3); aquí solo se persiste el efecto
    (evento, alerta y correo N1). El vencimiento de negociación se procesa aquí,
    cada minuto, porque Northflank Cron dispara esta ruta (`docs/04` §7.5).
    """
    initial_holds_released = await stands_service.release_expired_holds(db)
    negotiations_expired = await stands_service.expire_negotiations(db)
    warnings_created = (
        await alert_expiring_holds(db)
        + await alert_expiring_negotiations(db)
        + await alert_leads_without_first_contact(db)
    )
    invitations = await invitations_service.schedule_automatic(db)
    requeued = await requeue_stale_claims(db)
    health_problems = await check_automation_health(db)
    await internal_service.record_automation_run(
        db,
        workflow="tick",
        processed=initial_holds_released
        + negotiations_expired
        + warnings_created
        + invitations
        + requeued,
        detail={
            "initial_holds_released": initial_holds_released,
            "negotiations_expired": negotiations_expired,
            "warnings_created": warnings_created,
            "invitations_scheduled": invitations,
            "requeued": requeued,
            "health": health_problems,
        },
    )
    return {
        "initial_holds_released": initial_holds_released,
        "negotiations_expired": negotiations_expired,
        "warnings_created": warnings_created,
        "requeued": requeued,
        "health": "error" if health_problems else "ok",
    }


async def run_daily(db: AsyncSession) -> dict[str, Any]:
    """Alertas de inactividad y limpieza diaria (`docs/06` AF-02)."""
    alerts = await alert_inactive_items(db)
    cleaned = await cleanup_expired(db)
    await internal_service.record_automation_run(
        db,
        workflow="daily",
        processed=alerts,
        detail={"inactive_alerts": alerts, "cleaned": cleaned},
    )
    return {"alerts": alerts, "cleaned": cleaned}


async def check_automation_health(db: AsyncSession) -> list[dict[str, Any]]:
    """Tarea «Salud» de `tick` (`docs/06` AF-02): alerta de sistema si algo falla."""
    report = await internal_service.automation_health(db)
    problems: list[dict[str, Any]] = report["problems"]
    for problem in problems:
        await notify_admins(
            db,
            kind="alerta_sistema",
            payload={"workflow": "tick", "check": problem["check"], "detail": problem["detail"]},
            dedup_key=f"salud:{problem['check']}:{utc_now().date().isoformat()}",
        )
    return problems


async def alert_inactive_items(db: AsyncSession) -> int:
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


async def cleanup_expired(db: AsyncSession) -> dict[str, int]:
    """Limpieza diaria (`docs/06` AF-02): tokens vencidos y sesiones de chat antiguas.

    Los enlaces firmados no se guardan (se emiten con vencimiento, `files`),
    así que no hay nada que purgar de ellos.
    """
    tokens = await auth_service.purge_expired_tokens(db)
    chat_sessions = await chat_service.purge_old_sessions(db)
    return {"tokens": tokens, "chat_sessions": chat_sessions}


async def alert_expiring_holds(db: AsyncSession) -> int:
    """«Stand por expirar»: quedan `hold.warning_minutes` al bloqueo (`docs/06` AF-02).

    Una sola vez por bloqueo; llega al ejecutivo del lead y al administrador
    (`docs/05` §2.7). El umbral es configurable, 10 minutos por defecto.
    """
    warning_minutes = await _warning_minutes(db, "hold.warning_minutes")
    rows = await stands_service.holds_expiring(db, warning_minutes=warning_minutes)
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


async def alert_expiring_negotiations(db: AsyncSession) -> int:
    """«Negociación por vencer»: quedan `negotiation.warning_minutes` (`docs/05` §2.7).

    Una sola vez por negociación, al ejecutivo propietario y al administrador.
    """
    warning_minutes = await _warning_minutes(db, "negotiation.warning_minutes")
    rows = await stands_service.negotiations_expiring(db, warning_minutes=warning_minutes)
    created = 0
    for reservation, stand, lead in rows:
        payload = {
            "stand": stand.code,
            "lead": lead.code,
            "negotiation_expires_at": (
                reservation.negotiation_expires_at.isoformat()
                if reservation.negotiation_expires_at is not None
                else None
            ),
        }
        dedup_key = f"negociacion_por_vencer:{lead.id}:{stand.id}"
        if lead.executive_id is not None:
            created += await notify_user(
                db, user_id=lead.executive_id, kind="negociacion_por_vencer",
                payload=payload, dedup_key=dedup_key,
            )
        created += await notify_admins(
            db, kind="negociacion_por_vencer", payload=payload, dedup_key=dedup_key
        )
    return created


async def _warning_minutes(db: AsyncSession, key: str) -> int:
    """Aviso previo configurado; 10 minutos por defecto (`docs/12` §7)."""
    value = await get_numeric_setting(db, key, DEFAULT_WARNING_MINUTES)
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return DEFAULT_WARNING_MINUTES
    return minutes if minutes > 0 else DEFAULT_WARNING_MINUTES


async def alert_leads_without_first_contact(db: AsyncSession) -> int:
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


async def requeue_stale_claims(db: AsyncSession) -> int:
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
