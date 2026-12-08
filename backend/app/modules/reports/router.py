"""Rutas HTTP de reportes (`docs/03` §3.11); solo administrador."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.deps import DbSession, require_roles
from app.modules.reports import service as reports_service
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin/reports", tags=["admin-reportes"])
exec_router = APIRouter(prefix="/v1/exec/reports", tags=["exec-reportes"])

AdminUser = Depends(require_roles("admin"))
ExecUser = Depends(require_roles("ejecutivo", "admin"))


@admin_router.get("")
async def get_report(
    db: DbSession,
    user: User = AdminUser,
    since: Annotated[datetime | None, Query()] = None,
    until: Annotated[datetime | None, Query()] = None,
    executive_id: Annotated[int | None, Query()] = None,
    rubro_id: Annotated[int | None, Query()] = None,
    country: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Ocupación, ventas, embudo, desempeño por ejecutivo y origen de leads."""
    return await reports_service.report(
        db,
        since=since,
        until=until,
        executive_id=executive_id,
        rubro_id=rubro_id,
        country=country,
    )


@exec_router.get("")
async def exec_report(
    db: DbSession,
    user: User = ExecUser,
    since: Annotated[datetime | None, Query()] = None,
    until: Annotated[datetime | None, Query()] = None,
) -> dict[str, Any]:
    """«Mis reportes» (`docs/03` §4.5): solo la cartera propia."""
    return await reports_service.executive_report(db, user, since=since, until=until)
