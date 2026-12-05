"""Rutas HTTP del módulo `assignment` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.deps import DbSession, require_roles
from app.modules.users.models import User


admin_router = APIRouter(prefix="/v1/admin", tags=["admin-asignacion"])


AdminUser = Depends(require_roles("admin"))


@admin_router.post("/assignment/redistribute")
async def admin_redistribute(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    from app.modules.assignment.service import redistribute as redistribute_service

    reassigned = await redistribute_service(db, by_user=user.id)
    return {"reassigned": reassigned}
