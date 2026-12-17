"""Rutas HTTP del módulo `inbound` (`docs/04` §6.3).

Bandeja de respuestas entrantes del buzón central EMC (`docs/03` §3.8 y §6.2):
solo lectura y correlación manual; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.companies.models import Company
from app.modules.inbound import service as inbound_service
from app.modules.inbound.models import InboundMessage
from app.modules.inbound.schemas import InboundResolve, inbound_out
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-envios"])

AdminUser = Depends(require_roles("admin"))


async def _out(db: DbSession, row: InboundMessage) -> dict[str, Any]:
    company_name = (
        (await db.execute(select(Company.legal_name).where(Company.id == row.company_id)))
        .scalar_one_or_none()
        if row.company_id is not None
        else None
    )
    executive_name = (
        (await db.execute(select(User.full_name).where(User.id == row.assigned_executive_id)))
        .scalar_one_or_none()
        if row.assigned_executive_id is not None
        else None
    )
    return inbound_out(row, company_name=company_name, executive_name=executive_name)


@admin_router.get("/inbound")
async def admin_list_inbound(
    db: DbSession,
    user: User = AdminUser,
    status: str | None = Query(None),
    company_id: int | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    """Bandeja de respuestas entrantes (`docs/03` §3.8)."""
    stmt = select(InboundMessage)
    if status is not None:
        stmt = stmt.where(InboundMessage.status == status)
    if company_id is not None:
        stmt = stmt.where(InboundMessage.company_id == company_id)
    rows, next_cursor = await paginate(db, stmt, InboundMessage, cursor, limit)
    return page_dict([await _out(db, row) for row in rows], next_cursor)


@admin_router.get("/inbound/{inbound_id}")
async def admin_get_inbound(
    inbound_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    row = await db.get(InboundMessage, inbound_id)
    if row is None:
        raise ProblemError(404, "inbound_not_found")
    return await _out(db, row)


@admin_router.post("/inbound/{inbound_id}/resolve")
async def admin_resolve_inbound(
    inbound_id: int, payload: InboundResolve, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """Correlación manual de un correo en revisión (EMC-013, §3.8 «Resolver»)."""
    row = await inbound_service.resolve_message(
        db,
        user=user,
        inbound_id=inbound_id,
        company_id=payload.company_id,
        lead_id=payload.lead_id,
    )
    await db.commit()
    return await _out(db, row)
