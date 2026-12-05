"""Paginación por cursor (`docs/04` §6): listas ordenadas por `id` ascendente."""

from __future__ import annotations

from typing import Any, TypeVar

from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base

ModelT = TypeVar("ModelT", bound=Base)

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def clamp_limit(limit: int | None) -> int:
    if limit is None or limit <= 0:
        return DEFAULT_LIMIT
    return min(limit, MAX_LIMIT)


async def paginate[ModelT: Base](
    db: AsyncSession,
    stmt: Select[Any],
    model: type[ModelT],
    cursor: int | None,
    limit: int | None,
) -> tuple[list[ModelT], int | None]:
    """Ejecuta `stmt` con cursor por `id` y devuelve (filas, siguiente cursor)."""
    page_size = clamp_limit(limit)
    id_column = getattr(model, "id")  # noqa: B009 - id generico del paginador
    query = stmt.order_by(id_column.asc()).limit(page_size + 1)
    if cursor is not None:
        query = query.where(id_column > cursor)
    rows = list((await db.execute(query)).scalars())
    next_cursor = _id_of(rows[page_size - 1]) if len(rows) > page_size else None
    return rows[:page_size], next_cursor


def _id_of(row: Any) -> int:
    return int(getattr(row, "id"))  # noqa: B009 - id generico del paginador


def page_dict(items: list[Any], next_cursor: int | None) -> dict[str, Any]:
    return {"items": items, "next_cursor": next_cursor}
