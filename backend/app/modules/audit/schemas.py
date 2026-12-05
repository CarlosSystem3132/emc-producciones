"""schemas del módulo `audit`."""

from __future__ import annotations

from typing import Any

from app.modules.audit.models import AuditLog


def audit_out(entry: AuditLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "actor_user_id": entry.actor_user_id,
        "actor_kind": entry.actor_kind,
        "action": entry.action,
        "entity": entry.entity,
        "entity_id": entry.entity_id,
        "diff": entry.diff,
        "ip": entry.ip,
        "created_at": entry.created_at,
    }
