"""Tareas programadas del backend: `tick` y `daily` (`docs/06` AF-02, `docs/09`).

El scheduler interno del backend (`app.modules.internal.scheduler`) dispara estas
rutinas; `/v1/internal/tick` y `/v1/internal/daily` exponen exactamente lo mismo
para pruebas y para diagnóstico manual. **No hay dos implementaciones**: el
router delega aquí (`AGENTS.md` regla 4: los routers `internal/` son delgados).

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

#: Bloqueo con este tiempo o más transcurrido → aviso «Stand por expirar».
EXPIRING_ALERT_MINUTES = 20


async def run_tick(db: AsyncSession) -> dict[str, Any]:
    """Tareas programadas cada 5 minutos (`docs/06` AF-02).

    **La corrección no depende de n8n:** los bloqueos vencidos se exponen como
    Disponibles en toda lectura (`docs/02` §3); aquí solo se persiste el efecto
    (evento, alerta y correo N1).
    """
    released = await stands_service.release_expired_holds(db)
    expiring = await alert_expiring_holds(db)
    pending_contact = await alert_leads_without_first_contact(db)
    invitations = await invitations_service.schedule_automatic(db)
    requeued = await requeue_stale_claims(db)
    health_problems = await check_automation_health(db)
    await internal_service.record_automation_run(
        db,
        workflow="tick",
        processed=released + expiring + pending_contact + invitations + requeued,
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
