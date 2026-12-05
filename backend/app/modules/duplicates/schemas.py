"""Esquemas Pydantic del módulo `duplicates`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.modules.duplicates.models import DuplicateCandidate


class DuplicateResolve(BaseModel):
    action: str = Field(pattern="^(vincular|distinto|fusionar|revision)$")
    reason: str | None = Field(default=None, max_length=200)


def duplicate_out(candidate: DuplicateCandidate) -> dict[str, Any]:
    return {
        "id": candidate.id,
        "company_a": candidate.company_a,
        "company_b": candidate.company_b,
        "score": candidate.score,
        "signals": candidate.signals,
        "status": candidate.status,
        "resolved_by": candidate.resolved_by,
        "resolved_at": candidate.resolved_at,
    }
