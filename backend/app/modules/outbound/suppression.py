"""Lista de exclusión (`docs/06` AF-09): correos, dominios y teléfonos que no se contactan.

`outbound.service.suppression_reason` la consulta justo antes de cada envío; aquí
solo se administra la lista. Las funciones hacen `flush`; el router confirma.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.outbound.models import SuppressionList

SOURCE_MANUAL = "manual"


def normalize(kind: str, value: str) -> str:
    cleaned = value.strip().lower()
    if kind == "dominio":
        cleaned = cleaned.lstrip("@")
    return cleaned


def suppression_out(row: SuppressionList) -> dict[str, Any]:
    return {
        "id": row.id,
        "kind": row.kind,
        "value": row.value,
        "reason": row.reason,
        "source": row.source,
    }


async def list_all(db: AsyncSession) -> list[SuppressionList]:
    result = await db.execute(select(SuppressionList).order_by(SuppressionList.id))
    return list(result.scalars().all())


async def add(
    db: AsyncSession, *, kind: str, value: str, reason: str | None, user_id: int
) -> SuppressionList:
    normalized = normalize(kind, value)
    if not normalized:
        raise ProblemError(422, "validation_error", field="value")
    existing = (
        await db.execute(
            select(SuppressionList.id).where(
                SuppressionList.kind == kind, SuppressionList.value == normalized
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ProblemError(409, "conflict", reason="suppression_exists")

    row = SuppressionList(
        kind=kind,
        value=normalized,
        reason=reason,
        source=SOURCE_MANUAL,
        created_by=user_id,
    )
    db.add(row)
    await db.flush()
    return row


async def remove(db: AsyncSession, item_id: int) -> SuppressionList:
    row = await db.get(SuppressionList, item_id)
    if row is None:
        raise ProblemError(404, "not_found", entity="suppression")
    await db.delete(row)
    await db.flush()
    return row
