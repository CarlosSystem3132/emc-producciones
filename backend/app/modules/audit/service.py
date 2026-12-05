"""Auditoría (`AGENTS.md` regla 5 y 9): toda transición de stand y cada acción
sensible escribe `audit_log` en la misma transacción que el cambio.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog


def record(
    db: AsyncSession,
    *,
    action: str,
    entity: str,
    entity_id: int | str,
    actor_user_id: int | None = None,
    actor_kind: str = "usuario",
    diff: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_kind=actor_kind,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        diff=diff,
        ip=ip,
        created_at=datetime.now(UTC),
    )
    db.add(entry)
    return entry


def record_system(db: AsyncSession, *, action: str, entity: str, entity_id: int | str,
                  diff: dict[str, Any] | None = None) -> AuditLog:
    return record(db, action=action, entity=entity, entity_id=entity_id, actor_kind="sistema", diff=diff)
