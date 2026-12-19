"""Tablero del administrador, alertas e inicio del ejecutivo (`docs/03` §3.1 y §4.1).

Solo agregación de lectura: los datos ya están en las tablas del dominio y las
alertas son filas de `notifications` (`docs/04` §1.4). No hay reglas de negocio
propias en este módulo.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.modules.companies.models import Company
from app.modules.duplicates.models import DuplicateCandidate
from app.modules.leads.models import Lead
from app.modules.notifications import service as notifications_service
from app.modules.notifications.models import Notification
from app.modules.reservations.models import Reservation
from app.modules.settings import service as settings_service
from app.modules.settings.models import Event
from app.modules.stands.models import (
    STAND_BLOQUEADO_TEMPORAL,
    STAND_DISPONIBLE,
    STAND_RESERVADO,
    STAND_VENDIDO,
    Stand,
    Zone,
)
from app.modules.users.models import ExecutiveProfile, User

# Estados de una oportunidad abierta (`docs/05` §4).
OPEN_STAGES = (
    "nuevo",
    "contactado",
    "interesado",
    "propuesta_enviada",
    "negociacion",
    "reservado",
)


def _as_int(value: Any) -> int:
    return int(value or 0)


def _as_float(value: Any) -> float:
    return float(value or 0)


async def occupancy(db: AsyncSession) -> dict[str, Any]:
    """Ocupación del inventario por estado, zona y tipo (`docs/03` §3.1)."""
    rows = (
        await db.execute(
            select(Stand.status, Stand.type, Zone.name, func.count(Stand.id))
            .join(Zone, Zone.id == Stand.zone_id)
            .where(Stand.enabled.is_(True))
            .group_by(Stand.status, Stand.type, Zone.name)
        )
    ).all()

    by_status: dict[str, int] = {
        STAND_DISPONIBLE: 0,
        STAND_BLOQUEADO_TEMPORAL: 0,
        STAND_RESERVADO: 0,
        STAND_VENDIDO: 0,
    }
    by_zone: dict[str, dict[str, int]] = {}
    by_type: dict[str, dict[str, int]] = {}
    total = 0
    for status, stand_type, zone_name, count in rows:
        amount = int(count)
        total += amount
        by_status[status] = by_status.get(status, 0) + amount
        zone_slot = by_zone.setdefault(
            zone_name, {"disponible": 0, "reservado": 0, "vendido": 0, "total": 0}
        )
        type_slot = by_type.setdefault(
            stand_type, {"disponible": 0, "reservado": 0, "vendido": 0, "total": 0}
        )
        bucket = (
            "vendido" if status == STAND_VENDIDO
            else "reservado" if status in (STAND_RESERVADO, STAND_BLOQUEADO_TEMPORAL)
            else "disponible"
        )
        zone_slot[bucket] += amount
        zone_slot["total"] += amount
        type_slot[bucket] += amount
        type_slot["total"] += amount

    event = (await db.execute(select(Event))).scalars().first()
    goal: int | None = None
    if event is not None and isinstance(event.goals, dict):
        raw_goal = event.goals.get("ocupacion")
        if isinstance(raw_goal, (int, float)):
            goal = int(raw_goal)

    occupied = (
        by_status.get(STAND_RESERVADO, 0)
        + by_status.get(STAND_BLOQUEADO_TEMPORAL, 0)
        + by_status.get(STAND_VENDIDO, 0)
    )
    return {
        "total": total,
        "by_status": by_status,
        "by_zone": by_zone,
        "by_type": by_type,
        "occupied": occupied,
        "goal": goal,
    }


async def sales_summary(
    db: AsyncSession, *, since: datetime | None = None, until: datetime | None = None
) -> dict[str, Any]:
    """Ventas y anticipos (`docs/03` §3.1), con filtro de fechas sobre la venta."""
    stmt = select(
        func.count(Reservation.id),
        func.coalesce(func.sum(Reservation.total_amount), 0),
        func.coalesce(func.sum(Reservation.advance_amount), 0),
    ).where(Reservation.status == "vendido")
    if since is not None:
        stmt = stmt.where(Reservation.sold_at >= since)
    if until is not None:
        stmt = stmt.where(Reservation.sold_at <= until)
    count, total, advance = (await db.execute(stmt)).one()
    return {"sales": _as_int(count), "amount": _as_float(total), "advance": _as_float(advance)}


async def funnel(db: AsyncSession) -> dict[str, int]:
    """Embudo de seguimiento: oportunidades por etapa (`docs/03` §3.1)."""
    rows = (
        await db.execute(select(Lead.stage, func.count(Lead.id)).group_by(Lead.stage))
    ).all()
    return {stage: int(count) for stage, count in rows}


async def load_by_executive(db: AsyncSession) -> list[dict[str, Any]]:
    """Carga por ejecutivo (`docs/03` §3.1): oportunidades abiertas y ventas."""
    open_leads = (
        select(Lead.executive_id, func.count(Lead.id).label("open"))
        .where(Lead.stage.in_(OPEN_STAGES))
        .group_by(Lead.executive_id)
        .subquery()
    )
    sold = (
        select(Reservation.executive_id, func.count(Reservation.id).label("sales"))
        .where(Reservation.status == "vendido")
        .group_by(Reservation.executive_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(
                User.id,
                User.full_name,
                func.coalesce(open_leads.c.open, 0),
                func.coalesce(sold.c.sales, 0),
            )
            .outerjoin(open_leads, open_leads.c.executive_id == User.id)
            .outerjoin(sold, sold.c.executive_id == User.id)
            .where(User.role == "ejecutivo")
            .order_by(User.full_name)
        )
    ).all()
    return [
        {"user_id": user_id, "full_name": name, "open_leads": int(open_count), "sales": int(sales)}
        for user_id, name, open_count, sales in rows
    ]


async def leads_without_first_contact(db: AsyncSession) -> int:
    return _as_int(
        (
            await db.execute(
                select(func.count(Lead.id)).where(
                    Lead.stage == "nuevo", Lead.first_contact_at.is_(None)
                )
            )
        ).scalar_one()
    )


async def duplicates_pending(db: AsyncSession) -> int:
    """Duplicados pendientes de revisión (`docs/03` §3.1)."""
    return _as_int(
        (
            await db.execute(
                select(func.count(DuplicateCandidate.id)).where(
                    DuplicateCandidate.status == "pendiente"
                )
            )
        ).scalar_one()
    )


async def inactive_items(
    db: AsyncSession, *, limit: int | None = 10, executive_id: int | None = None
) -> dict[str, Any]:
    """Oportunidades abiertas sin actividad tras `alerts.inactive_days` (`docs/03` §3.1).

    Cuenta también como «reserva sin actividad»: la reserva vive sobre su lead y
    la inactividad se mide por `last_activity_at` (`docs/06` AF-02, «daily»).
    Con `executive_id` se restringe a su cartera (`docs/03` §4.1).
    """
    days = int(await settings_service.get_numeric_setting(db, "alerts.inactive_days", 7))
    threshold = utc_now() - timedelta(days=days)
    conditions = [Lead.stage.in_(OPEN_STAGES), Lead.last_activity_at <= threshold]
    if executive_id is not None:
        conditions.append(Lead.executive_id == executive_id)
    stmt = (
        select(Lead.id, Lead.code, Company.legal_name, Lead.last_activity_at, Lead.executive_id)
        .join(Company, Company.id == Lead.company_id)
        .where(*conditions)
        .order_by(Lead.last_activity_at.asc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = (await db.execute(stmt)).all()
    total = _as_int(
        (await db.execute(select(func.count(Lead.id)).where(*conditions))).scalar_one()
    )
    return {
        "days": days,
        "count": total,
        "items": [
            {
                "lead_id": lead_id,
                "lead_code": code,
                "company": legal_name,
                "last_activity_at": last_activity.isoformat() if last_activity else None,
                "executive_id": executive_id,
            }
            for lead_id, code, legal_name, last_activity, executive_id in rows
        ],
    }


async def admin_dashboard(
    db: AsyncSession,
    user: User,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, Any]:
    """Todo lo que muestra el Inicio del administrador (`docs/03` §3.1)."""
    return {
        "occupancy": await occupancy(db),
        "sales": await sales_summary(db, since=since, until=until),
        "funnel": await funnel(db),
        "leads_without_first_contact": await leads_without_first_contact(db),
        "load_by_executive": await load_by_executive(db),
        "duplicates_pending": await duplicates_pending(db),
        "inactive": await inactive_items(db),
        "alerts": await alert_items(db, user),
    }


async def alert_items(db: AsyncSession, user: User, *, limit: int = 20) -> dict[str, Any]:
    """Alertas del panel con contador (`docs/03` §3.1): filas de `notifications`."""
    unread = await notifications_service.unread_count(db, user.id)
    rows = (
        await db.execute(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.id.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {
        "count": unread,
        "items": [notifications_service.notification_out(row) for row in rows],
    }


async def executive_home(db: AsyncSession, user: User) -> dict[str, Any]:
    """Inicio del ejecutivo (`docs/03` §4.1): tarjetas, meta, «Hoy» y alertas."""
    executive_id = user.id
    cards: dict[str, Any] = {
        "active": _as_int(
            (
                await db.execute(
                    select(func.count(Lead.id)).where(
                        Lead.executive_id == executive_id, Lead.stage.in_(OPEN_STAGES)
                    )
                )
            ).scalar_one()
        ),
        "new_uncontacted": _as_int(
            (
                await db.execute(
                    select(func.count(Lead.id)).where(
                        Lead.executive_id == executive_id,
                        Lead.stage == "nuevo",
                        Lead.first_contact_at.is_(None),
                    )
                )
            ).scalar_one()
        ),
        "proposals": _as_int(
            (
                await db.execute(
                    select(func.count(Lead.id)).where(
                        Lead.executive_id == executive_id,
                        Lead.stage.in_(("propuesta_enviada", "negociacion")),
                    )
                )
            ).scalar_one()
        ),
    }
    reservations = (
        await db.execute(
            select(func.count(Reservation.id)).where(
                Reservation.executive_id == executive_id, Reservation.status == "reservado"
            )
        )
    ).scalar_one()
    sales_count, sales_amount = (
        await db.execute(
            select(
                func.count(Reservation.id),
                func.coalesce(func.sum(Reservation.total_amount), 0),
            ).where(Reservation.executive_id == executive_id, Reservation.status == "vendido")
        )
    ).one()
    cards["reservations"] = _as_int(reservations)
    cards["sales"] = _as_int(sales_count)
    cards["amount"] = _as_float(sales_amount)

    profile = await db.get(ExecutiveProfile, executive_id)
    goal = profile.sales_goal if profile is not None else None

    now = utc_now()
    today_rows = (
        await db.execute(
            select(Lead.id, Lead.code, Lead.next_action_at, Company.legal_name)
            .join(Company, Company.id == Lead.company_id)
            .where(
                Lead.executive_id == executive_id,
                Lead.stage.in_(OPEN_STAGES),
                Lead.next_action_at.is_not(None),
            )
            .order_by(Lead.next_action_at.asc())
            .limit(20)
        )
    ).all()
    today = [
        {
            "lead_id": lead_id,
            "lead_code": code,
            "company": legal_name,
            "next_action_at": next_action.isoformat() if next_action else None,
            "overdue": bool(next_action and next_action <= now),
        }
        for lead_id, code, next_action, legal_name in today_rows
    ]

    alerts = await alert_items(db, user)
    return {
        "cards": cards,
        "sales_goal": goal,
        "today": today,
        "inactive": await inactive_items(db, executive_id=executive_id),
        "alerts": alerts,
    }
