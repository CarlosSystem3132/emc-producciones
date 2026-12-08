"""Rutas HTTP del módulo `dashboard` (`docs/04` §6.3 «Otros» y §6.4 «Inicio»)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.deps import DbSession, require_roles
from app.modules.dashboard import service as dashboard_service
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-tablero"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-inicio"])

AdminUser = Depends(require_roles("admin"))
ExecUser = Depends(require_roles("ejecutivo", "admin"))


@admin_router.get("/dashboard")
async def admin_dashboard(
    db: DbSession,
    user: User = AdminUser,
    since: Annotated[datetime | None, Query()] = None,
    until: Annotated[datetime | None, Query()] = None,
) -> dict[str, Any]:
    """Tarjetas del Inicio del administrador (`docs/03` §3.1)."""
    return await dashboard_service.admin_dashboard(db, user, since=since, until=until)


@admin_router.get("/alerts")
async def admin_alerts(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    """Alertas con contador (`docs/03` §3.1)."""
    return await dashboard_service.alert_items(db, user)


@exec_router.get("/home")
async def exec_home(db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    """Inicio del ejecutivo (`docs/03` §4.1)."""
    return await dashboard_service.executive_home(db, user)
