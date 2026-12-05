"""schemas del módulo `assignment`."""

from __future__ import annotations

from typing import Any

from app.modules.assignment.models import AssignmentHistory


def assignment_out(entry: AssignmentHistory) -> dict[str, Any]:
    return {
        "id": entry.id,
        "lead_id": entry.lead_id,
        "from_executive": entry.from_executive,
        "to_executive": entry.to_executive,
        "reason": entry.reason,
        "by_user": entry.by_user,
    }
