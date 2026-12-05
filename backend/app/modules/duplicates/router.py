"""Rutas HTTP del módulo `duplicates` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from datetime import UTC
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.companies.models import Company
from app.modules.duplicates.models import DuplicateCandidate
from app.modules.duplicates.schemas import DuplicateResolve, duplicate_out
from app.modules.users.models import User


admin_router = APIRouter(prefix="/v1/admin", tags=["admin-duplicados"])


AdminUser = Depends(require_roles("admin"))

_SEGUIMIENTO_STAGES = (
    "sin_seguimiento", "invitada", "nuevo", "contactado", "interesado",
    "propuesta_enviada", "negociacion", "reservado", "vendido", "descartado",
)


@admin_router.get("/duplicates")
async def admin_list_duplicates(
    db: DbSession,
    user: User = AdminUser,
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = select(DuplicateCandidate)
    if status is not None:
        stmt = stmt.where(DuplicateCandidate.status == status)
    rows, next_cursor = await paginate(db, stmt, DuplicateCandidate, cursor, limit)
    return page_dict([duplicate_out(d) for d in rows], next_cursor)


@admin_router.post("/duplicates/{candidate_id}/resolve")
async def admin_resolve_duplicate(
    candidate_id: int, payload: DuplicateResolve, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    candidate = await db.get(DuplicateCandidate, candidate_id)
    if candidate is None:
        raise ProblemError(404, "not_found", entity="duplicate")
    if candidate.status != "pendiente":
        raise ProblemError(409, "already_processed")

    action = payload.action
    if action == "revision":
        return duplicate_out(candidate)

    if action == "fusionar":
        await _merge_companies(db, candidate.company_a, candidate.company_b, user.id)
        candidate.status = "fusionado"
    elif action == "vincular":
        candidate.status = "vinculado"
    else:
        candidate.status = "distinto"

    candidate.resolved_by = user.id
    from datetime import datetime

    candidate.resolved_at = datetime.now(UTC)
    from app.modules.audit import service as audit_service

    audit_service.record(
        db, action="duplicado_resuelto", entity="duplicate_candidate", entity_id=candidate.id,
        actor_user_id=user.id, diff={"action": action, "reason": payload.reason},
    )
    await db.commit()
    return duplicate_out(candidate)

async def _merge_companies(db: DbSession, company_a: int, company_b: int, actor_id: int) -> None:
    """Fusión: mueve contactos, oportunidades y actividades a la empresa A.

    La empresa B queda `descartada` (nunca se borra, para conservar la auditoría).
    """
    from app.modules.companies.models import Contact
    from app.modules.leads.models import Activity, Lead

    keep = await db.get(Company, company_a)
    merged = await db.get(Company, company_b)
    if keep is None or merged is None:
        raise ProblemError(404, "not_found", entity="company")

    for contact in (await db.execute(select(Contact).where(Contact.company_id == company_b))).scalars():
        contact.company_id = company_a
    for lead in (await db.execute(select(Lead).where(Lead.company_id == company_b))).scalars():
        lead.company_id = company_a
    for activity in (
        await db.execute(select(Activity).where(Activity.company_id == company_b))
    ).scalars():
        activity.company_id = company_a

    merged.status = "descartada"
    if keep.owner_executive_id is None:
        keep.owner_executive_id = merged.owner_executive_id
