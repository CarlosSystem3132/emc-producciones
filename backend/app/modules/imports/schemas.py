"""Esquemas Pydantic del módulo `imports` (`docs/04` §6.3 y §6.4)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.imports.models import Import, ImportRow


class ImportCreate(BaseModel):
    filename: str | None = Field(default=None, max_length=200)
    rows: list[dict[str, Any]] = Field(min_length=1)


class ImportConfirm(BaseModel):
    """Confirmación de una carga administrativa (`docs/04` §4.1)."""

    assignment_mode: Literal["equitativa", "ejecutivo_especifico", "sin_asignar"]
    owner_executive_id: int | None = None


class RowDecision(BaseModel):
    """Motivo de un rechazo (`docs/03` §3.2.1)."""

    reason: str | None = Field(default=None, max_length=300)


class BatchDecision(BaseModel):
    row_ids: list[int] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=300)


def import_out(import_row: Import) -> dict[str, Any]:
    return {
        "id": import_row.id,
        "user_id": import_row.user_id,
        "submitted_by_exec_id": import_row.submitted_by_exec_id,
        "filename": import_row.filename,
        "total": import_row.total,
        "ok": import_row.ok,
        "duplicates": import_row.duplicates,
        "errors": import_row.errors,
        "status": import_row.status,
        "assignment_mode": import_row.assignment_mode,
        "reviewed_by": import_row.reviewed_by,
        "reviewed_at": import_row.reviewed_at,
        "created_at": import_row.created_at,
    }


def row_out(row: ImportRow) -> dict[str, Any]:
    """Fila revisable (`docs/03` §3.2.1): conserva el contenido original de la fila
    para que el administrador pueda decidir y el posible duplicado que la afecta.
    """
    return {
        "id": row.id,
        "row_number": row.row_number,
        "raw": row.raw,
        "result": row.result,
        "detail": row.detail,
        "approved_at": row.approved_at,
        "rejection_reason": row.rejection_reason,
    }
