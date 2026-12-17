"""Esquemas Pydantic del módulo `inbound` (`docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.modules.inbound.models import InboundMessage


class InboundResolve(BaseModel):
    """Correlación manual desde la bandeja administrativa (§3.8)."""

    company_id: int
    lead_id: int | None = None


def inbound_out(
    row: InboundMessage,
    *,
    company_name: str | None = None,
    executive_name: str | None = None,
) -> dict[str, Any]:
    return {
        "id": row.id,
        "message_id": row.message_id,
        "from_address": row.from_address,
        "to_address": row.to_address,
        "subject": row.subject,
        "body_text": row.body_text,
        "received_at": row.received_at,
        "status": row.status,
        "company_id": row.company_id,
        "company_name": company_name,
        "contact_id": row.contact_id,
        "lead_id": row.lead_id,
        "assigned_executive_id": row.assigned_executive_id,
        "executive_name": executive_name,
        "processed_at": row.processed_at,
    }
