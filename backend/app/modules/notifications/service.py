"""Notificaciones del panel (`docs/04` §1.4): alertas con `dedup_key` único.

Las alertas de sistema se crean para cada administrador.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications.models import Notification
from app.modules.users.models import User

CRITICAL_KINDS = ("asignacion_sin_candidatos",)


async def notify_user(
    db: AsyncSession,
    user_id: int,
    kind: str,
    payload: dict[str, Any] | None = None,
    dedup_key: str | None = None,
) -> int:
    """Crea una notificación. Devuelve 1 si la creó y 0 si `dedup_key` ya existía."""
    if dedup_key is not None:
        existing = await db.execute(select(Notification).where(Notification.dedup_key == dedup_key))
        if existing.scalar_one_or_none() is not None:
            return 0
    db.add(
        Notification(
            user_id=user_id,
            kind=kind,
            payload=payload,
            channel="panel",
            dedup_key=dedup_key,
            sent_at=datetime.now(UTC),
        )
    )
    return 1


async def notify_admins(
    db: AsyncSession,
    kind: str,
    payload: dict[str, Any] | None = None,
    dedup_key: str | None = None,
) -> int:
    """Alerta para cada administrador. `dedup_key` por administrador para no duplicar."""
    admins = (await db.execute(select(User).where(User.role == "admin", User.status == "activo"))).scalars()
    created = 0
    for admin in admins:
        per_user_key = f"{dedup_key}:{admin.id}" if dedup_key else None
        created += await notify_user(db, admin.id, kind, payload, per_user_key)
    return created
