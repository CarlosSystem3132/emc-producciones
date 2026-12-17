"""Salud de la automatización (`docs/06` AF-02 «Salud», AF-11).

Reúne las comprobaciones que `tick` debe hacer y que `GET /health/automation`
expone fuera de la ventana operativa: latido de la automatización
(`automation_runs`, registrado por Northflank Cron y por los workflows de n8n),
atraso de la cola de envío y estado de las cuentas de envío.

No hay reglas de negocio aquí: solo lectura y diagnóstico.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import business_hours
from app.core.clock import utc_now
from app.modules.internal.models import AutomationRun
from app.modules.outbound.models import OutboundMessage
from app.modules.settings.models import SenderAccount
from app.modules.settings.service import get_setting

# Sin latido durante este tiempo, con la ventana abierta, la automatización se considera detenida.
HEARTBEAT_TOLERANCE_MINUTES = 30
# Sin latido en absoluto durante este tiempo, a cualquier hora.
HEARTBEAT_MAX_AGE_HOURS = 26
# Un mensaje `en_cola` con más de este retraso indica cola atrasada.
QUEUE_LAG_MINUTES = 30


async def last_heartbeat(db: AsyncSession) -> datetime | None:
    return (
        await db.execute(select(func.max(AutomationRun.created_at)))
    ).scalar_one_or_none()


async def last_run_at(db: AsyncSession, workflow: str) -> datetime | None:
    """Última ejecución registrada de un workflow (`docs/06` §3.1).

    La rutina `daily` lo usa para deduplicar su ejecución después de un reinicio:
    una tarea programada no debe repetirse el mismo día.
    """
    return (
        await db.execute(
            select(func.max(AutomationRun.created_at)).where(AutomationRun.workflow == workflow)
        )
    ).scalar_one_or_none()


async def record_automation_run(
    db: AsyncSession, *, workflow: str, processed: int = 0, detail: Any = None, status: str = "ok"
) -> None:
    """Latido de n8n (`docs/06` §3.1): cada llamada interna registra su ejecución.

    Única forma de escribir `automation_runs` en la API.
    """
    db.add(
        AutomationRun(
            workflow=workflow,
            status=status,
            processed=processed,
            detail=detail,
            created_at=utc_now(),
        )
    )
    await db.commit()


async def inside_operational_window(db: AsyncSession) -> bool:
    """`automation.window` (`docs/04` §1.1): lunes a sábado 08:00-20:00 por defecto."""
    window = await get_setting(db, "automation.window")
    schedule = business_hours.parse_schedule(window)
    if schedule is None or not schedule.restricted:
        return True
    tz = business_hours.timezone_or_utc(await get_setting(db, "business.timezone"))
    local = utc_now().astimezone(tz)
    if schedule.days and local.isoweekday() not in schedule.days:
        return False
    return schedule.start <= local.time() <= schedule.end


async def automation_health(db: AsyncSession) -> dict[str, Any]:
    """Devuelve `{"status": "ok"|"error", "problems": [...]}`."""
    problems: list[dict[str, Any]] = []
    now = utc_now()

    # 1) Latido de la automatización (Northflank Cron y workflows de n8n).
    heartbeat = await last_heartbeat(db)
    age_minutes = (now - heartbeat).total_seconds() / 60 if heartbeat else None
    stale_inside_window = await inside_operational_window(db) and (
        age_minutes is None or age_minutes > HEARTBEAT_TOLERANCE_MINUTES
    )
    too_old = age_minutes is not None and age_minutes > HEARTBEAT_MAX_AGE_HOURS * 60
    if stale_inside_window or too_old or heartbeat is None:
        problems.append(
            {
                "check": "automation_heartbeat",
                "detail": None if heartbeat else "sin_ejecuciones",
            }
        )

    # 2) Atraso de la cola de envío.
    lagging = (
        await db.execute(
            select(func.count(OutboundMessage.id)).where(
                OutboundMessage.status == "en_cola",
                OutboundMessage.scheduled_at <= now - timedelta(minutes=QUEUE_LAG_MINUTES),
            )
        )
    ).scalar_one()
    if lagging:
        problems.append({"check": "outbound_backlog", "detail": int(lagging)})

    # 3) Cuentas de envío: sin ninguna activa no sale correo.
    active_accounts = (
        await db.execute(
            select(func.count(SenderAccount.id)).where(SenderAccount.status == "activa")
        )
    ).scalar_one()
    if not active_accounts:
        problems.append({"check": "sender_accounts", "detail": 0})

    return {"status": "error" if problems else "ok", "problems": problems}
