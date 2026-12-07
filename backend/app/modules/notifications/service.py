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


def notification_out(row: Notification) -> dict[str, Any]:
    """Fila de la campana de notificaciones (`docs/03` §2)."""
    return {
        "id": row.id,
        "kind": row.kind,
        "payload": row.payload,
        "channel": row.channel,
        "read_at": row.read_at.isoformat() if row.read_at else None,
        "sent_at": row.sent_at.isoformat() if row.sent_at else None,
    }


async def unread_count(db: AsyncSession, user_id: int) -> int:
    from sqlalchemy import func

    return int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == user_id, Notification.read_at.is_(None)
                )
            )
        ).scalar_one()
    )


async def mark_read(
    db: AsyncSession, user_id: int, notification_id: int
) -> Notification | None:
    """Marca una notificación propia como leída; `None` si no existe o es ajena."""
    row = await db.get(Notification, notification_id)
    if row is None or row.user_id != user_id:
        return None
    if row.read_at is None:
        from datetime import UTC, datetime

        row.read_at = datetime.now(UTC)
        await db.commit()
    return row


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
