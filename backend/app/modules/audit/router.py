"""Rutas HTTP del módulo `audit` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.pagination import page_dict, paginate
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import audit_out
from app.modules.users.models import User


admin_router = APIRouter(prefix="/v1/admin", tags=["admin-auditoria"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/audit")
async def admin_list_audit(
    db: DbSession,
    user: User = AdminUser,
    entity: str | None = Query(None),
    entity_id: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = select(AuditLog)
    if entity is not None:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    rows, next_cursor = await paginate(db, stmt, AuditLog, cursor, limit)
    return page_dict([audit_out(a) for a in rows], next_cursor)
