"""Esquemas Pydantic del módulo `imports`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.modules.imports.models import Import


class ImportCreate(BaseModel):
    filename: str | None = Field(default=None, max_length=200)
    rows: list[dict[str, Any]] = Field(min_length=1)


class ImportOwner(BaseModel):
    owner_executive_id: int | None = None


def import_out(import_row: Import) -> dict[str, Any]:
    return {
        "id": import_row.id,
        "user_id": import_row.user_id,
        "filename": import_row.filename,
        "total": import_row.total,
        "ok": import_row.ok,
        "duplicates": import_row.duplicates,
        "errors": import_row.errors,
        "status": import_row.status,
    }
