"""Rutas HTTP del módulo `notifications` (`docs/04` §6.3 y §6.4).

La campana de notificaciones vive en la barra superior de todos los paneles
(`docs/03` §2), así que ambas superficies de rol exponen las mismas dos rutas.
Cada usuario solo ve y marca **las suyas**.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.notifications.models import Notification
from app.modules.notifications import service as notifications_service
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-notificaciones"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-notificaciones"])

AnyUser = Depends(require_roles("admin", "ejecutivo"))


async def _list_notifications(
    db: DbSession,
    user: User,
    *,
    unread: bool,
    cursor: int | None,
    limit: int | None,
) -> dict[str, Any]:
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows, next_cursor = await paginate(db, stmt, Notification, cursor, limit)
    return page_dict([notifications_service.notification_out(r) for r in rows], next_cursor)


async def _mark_read(db: DbSession, user: User, notification_id: int) -> dict[str, Any]:
    row = await notifications_service.mark_read(db, user.id, notification_id)
    if row is None:
        raise ProblemError(404, "not_found", entity="notification")
    return notifications_service.notification_out(row)


@exec_router.get("/notifications")
async def exec_list_notifications(
    db: DbSession,
    user: User = AnyUser,
    unread: bool = Query(False),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await _list_notifications(db, user, unread=unread, cursor=cursor, limit=limit)


@exec_router.post("/notifications/{notification_id}/read")
async def exec_mark_read(
    notification_id: int, db: DbSession, user: User = AnyUser
) -> dict[str, Any]:
    return await _mark_read(db, user, notification_id)


@admin_router.get("/notifications")
async def admin_list_notifications(
    db: DbSession,
    user: User = AnyUser,
    unread: bool = Query(False),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await _list_notifications(db, user, unread=unread, cursor=cursor, limit=limit)


@admin_router.post("/notifications/{notification_id}/read")
async def admin_mark_read(
    notification_id: int, db: DbSession, user: User = AnyUser
) -> dict[str, Any]:
    return await _mark_read(db, user, notification_id)
