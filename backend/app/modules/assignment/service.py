"""Asignación equitativa de empresas y oportunidades (`docs/04` §3, `docs/01` §5.1).

1. Candidatos: ejecutivos `activo`, con `accepts_assignments` y WhatsApp válido.
2. Carga = cantidad de **empresas activas** (`prospecto`, `en_gestion`, `cliente`)
   propiedad del ejecutivo. No se cuentan leads ni empresas `descartada`.
3. Menor cantidad de empresas activas; empate por cursor rotativo persistente
   (el menos recientemente seleccionado).
4. `pg_advisory_xact_lock` evita asignaciones simultáneas; se registra en
   `assignment_history`.
5. La empresa sin propietario queda a nombre del ejecutivo asignado.
6. Ejecutivo bloqueado o desactivado: sus oportunidades abiertas quedan marcadas
   para reasignar y se alerta al administrador.
7. Sin candidatos: lead sin asignar y alerta crítica.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assignment.models import AssignmentHistory
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company
from app.modules.leads.models import Lead
from app.modules.notifications.service import notify_admins
from app.modules.users.models import ExecutiveProfile, User

#: Estados de empresa que cuentan como cartera activa (`docs/12` §2).
ACTIVE_COMPANY_STATES = ("prospecto", "en_gestion", "cliente")

#: Clave estable para el candado de asignación (cualquier entero fijo es válido).
ASSIGNMENT_LOCK_KEY = 815_2027

#: Referencia del cursor rotativo para quien aún no fue seleccionado.
_NEVER = datetime.min.replace(tzinfo=UTC)


def _last_selected(*moments: datetime | None) -> datetime | None:
    """Última selección conocida del ejecutivo (`docs/04` §3, cursor rotativo)."""
    known = [moment for moment in moments if moment is not None]
    return max(known) if known else None


async def _candidates(db: AsyncSession) -> list[tuple[User, int, datetime | None]]:
    """Ejecutivos elegibles con (carga de empresas activas, última selección).

    La última selección une el historial de asignaciones con la empresa más
    reciente que recibió el ejecutivo: cubre la asignación de oportunidades y la
    incorporación de empresas por importación.
    """
    load = (
        select(Company.owner_executive_id, func.count(Company.id).label("load"))
        .where(Company.status.in_(ACTIVE_COMPANY_STATES))
        .group_by(Company.owner_executive_id)
        .subquery()
    )
    last_company = (
        select(Company.owner_executive_id, func.max(Company.created_at).label("last"))
        .group_by(Company.owner_executive_id)
        .subquery()
    )
    last_assignment = (
        select(
            AssignmentHistory.to_executive,
            func.max(AssignmentHistory.created_at).label("last"),
        )
        .group_by(AssignmentHistory.to_executive)
        .subquery()
    )
    query = (
        select(User, func.coalesce(load.c.load, 0), last_company.c.last, last_assignment.c.last)
        .join(ExecutiveProfile, ExecutiveProfile.user_id == User.id)
        .outerjoin(load, load.c.owner_executive_id == User.id)
        .outerjoin(last_company, last_company.c.owner_executive_id == User.id)
        .outerjoin(last_assignment, last_assignment.c.to_executive == User.id)
        .where(
            User.role == "ejecutivo",
            User.status == "activo",
            ExecutiveProfile.accepts_assignments.is_(True),
            ExecutiveProfile.whatsapp_e164.is_not(None),
        )
    )
    rows = await db.execute(query)
    return [
        (row[0], int(row[1]), _last_selected(row[2], row[3]))
        for row in rows.all()
    ]


async def choose_executive(db: AsyncSession) -> int | None:
    """Elige el ejecutivo con menor cartera activa.

    El empate se resuelve con el cursor rotativo persistente: se prefiere al
    ejecutivo **menos recientemente seleccionado** (`docs/04` §3).
    """
    await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ASSIGNMENT_LOCK_KEY})
    candidates = await _candidates(db)
    if not candidates:
        return None
    ordered = sorted(
        candidates,
        key=lambda item: (item[1], item[2] is not None, item[2] or _NEVER, item[0].id),
    )
    return ordered[0][0].id


async def assign_lead(
    db: AsyncSession,
    lead: Lead,
    *,
    reason: str = "auto",
    by_user: int | None = None,
    to_executive: int | None = None,
) -> int | None:
    """Asigna la oportunidad y registra `assignment_history`.

    `to_executive` fuerza una asignación manual; sin él se elige por cartera
    activa.
    """
    previous = lead.executive_id
    if to_executive is None:
        to_executive = await choose_executive(db)

    lead.executive_id = to_executive
    company = await db.get(Company, lead.company_id)
    if company is not None and company.owner_executive_id is None and to_executive is not None:
        company.owner_executive_id = to_executive

    db.add(
        AssignmentHistory(
            lead_id=lead.id,
            from_executive=previous,
            to_executive=to_executive,
            reason=reason,
            by_user=by_user,
        )
    )
    audit_service.record(
        db, action="lead_asignado", entity="lead", entity_id=lead.id,
        actor_user_id=by_user, actor_kind="usuario" if by_user else "sistema",
        diff={"from": previous, "to": to_executive, "reason": reason},
    )
    if to_executive is None:
        # Sin candidatos: lead sin asignar y alerta crítica (`docs/04` §3).
        await notify_admins(
            db, "asignacion_sin_candidatos", {"lead_id": lead.id},
            dedup_key=f"sin-candidatos:{lead.id}",
        )
    return to_executive


async def mark_for_reassignment(db: AsyncSession, executive_id: int, *, by_user: int | None) -> int:
    """Marca las oportunidades abiertas de un ejecutivo bloqueado/desactivado
    (`docs/04` §3.6) y alerta al administrador."""
    result = await db.execute(
        select(Lead).where(
            Lead.executive_id == executive_id,
            Lead.stage.not_in(("vendido", "descartado")),
        )
    )
    leads = list(result.scalars())
    for lead in leads:
        db.add(
            AssignmentHistory(
                lead_id=lead.id,
                from_executive=executive_id,
                to_executive=None,
                reason="bloqueo_ejecutivo",
                by_user=by_user,
            )
        )
        lead.executive_id = None
    if leads:
        await notify_admins(
            db, "reasignacion_pendiente",
            {"executive_id": executive_id, "leads": len(leads)},
            dedup_key=f"reasignar:{executive_id}",
        )
    # Sin commit: la transacción la posee quien llama (`set_user_status`).
    await db.flush()
    return len(leads)


async def redistribute(db: AsyncSession, *, by_user: int) -> int:
    """Reasigna las oportunidades sin ejecutivo (reasignación masiva)."""
    result = await db.execute(
        select(Lead).where(
            Lead.executive_id.is_(None), Lead.stage.not_in(("vendido", "descartado"))
        )
    )
    leads = list(result.scalars())
    for lead in leads:
        await assign_lead(db, lead, reason="reasignacion_masiva", by_user=by_user)
    await db.commit()
    return len(leads)
