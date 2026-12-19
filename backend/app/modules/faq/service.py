"""Preguntas frecuentes del chat (`docs/03` §3.10, `docs/04` §1.5, `docs/06` AF-06).

La búsqueda es de **texto completo en español** sobre `faq_items.search`
(índice GIN, `docs/04` §1.6). El vector de búsqueda se calcula una sola vez en
`_search_document`, que usan la creación y la edición: no se reimplementa.

La configuración de idioma (`'spanish'`) y la normalización de rango (`32`) se
inyectan como **literales SQL** (`literal_column`) porque las sobrecargas de
`to_tsvector`/`to_tsquery` reciben un `regconfig` y PostgreSQL solo lo resuelve
desde un literal de tipo desconocido, no desde un parámetro `text`.

El umbral de coincidencia vive en `FAQ_RANK_THRESHOLD` para poder ajustarlo sin
tocar la lógica del chat.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import ColumnElement, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.faq.models import FaqItem
from app.modules.faq.schemas import FaqCreate, FaqMatch, FaqPatch, faq_out

#: Configuración de diccionario español de PostgreSQL.
SPANISH: ColumnElement[str] = literal_column("'spanish'")

#: `ts_rank_cd` con normalización 32 = rank/(rank+1), acotado a 0..1.
RANK_NORMALIZED: ColumnElement[str] = literal_column("32")

#: Consulta máxima de términos que se envía a `to_tsquery` (evita consultas gigantes).
MAX_QUERY_TERMS = 12

#: Por debajo de este rango la coincidencia es demasiado débil y el chat responde
#: con el mensaje de respaldo configurado (AF-06, `docs/06`); no existe agente de IA.
FAQ_RANK_THRESHOLD = 0.02

_WORD_RE = re.compile(r"[a-z0-9áéíóúüñ]+", re.IGNORECASE)


def _tokens(text: str) -> list[str]:
    """Términos de consulta: minúsculas, sin signos y sin repetidos, en orden."""
    seen: list[str] = []
    for word in _WORD_RE.findall(text.lower()):
        if word not in seen:
            seen.append(word)
    return seen[:MAX_QUERY_TERMS]


def _search_document(row: FaqItem) -> str:
    """Texto indexado de una pregunta frecuente (pregunta, respuesta y claves)."""
    parts = [row.question or "", row.answer or "", " ".join(row.keywords or [])]
    return " ".join(part for part in parts if part).strip()


def _search_vector(document: str) -> Any:
    return func.to_tsvector(SPANISH, document)


def _query_expression(terms: list[str]) -> Any:
    """Consulta OR: premia el rango y evita que una sola palabra rara bloquee."""
    return func.to_tsquery(SPANISH, " | ".join(terms))


async def get_or_404(db: AsyncSession, faq_id: int) -> FaqItem:
    item = await db.get(FaqItem, faq_id)
    if item is None:
        raise ProblemError(404, "not_found", entity="faq")
    return item


async def list_items(
    db: AsyncSession, cursor: int | None, limit: int | None
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(FaqItem), FaqItem, cursor, limit)
    return page_dict([faq_out(row) for row in rows], next_cursor)


async def create_item(db: AsyncSession, payload: FaqCreate) -> dict[str, Any]:
    row = FaqItem(**payload.model_dump())
    row.search = _search_vector(_search_document(row))
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return faq_out(row)


async def update_item(
    db: AsyncSession, faq_id: int, payload: FaqPatch
) -> dict[str, Any]:
    row = await get_or_404(db, faq_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    row.search = _search_vector(_search_document(row))
    await db.commit()
    await db.refresh(row)
    return faq_out(row)


async def delete_item(db: AsyncSession, faq_id: int) -> None:
    row = await get_or_404(db, faq_id)
    await db.delete(row)
    await db.commit()


async def search(
    db: AsyncSession, text: str, *, limit: int = 3, only_active: bool = True
) -> list[FaqMatch]:
    """Mejores coincidencias ordenadas por afinidad (`docs/06` AF-06).

    El índice GIN de `search` selecciona las candidatas y `ts_rank_cd` las
    ordena. Una coincidencia de **palabra clave** siempre gana: son las claves
    que el administrador marca como sinónimos (`docs/03` §3.10).
    """
    terms = _tokens(text)
    if not terms:
        return []
    normalized_query = " ".join(terms)
    query = _query_expression(terms)
    rank = func.ts_rank_cd(FaqItem.search, query, RANK_NORMALIZED)
    stmt = (
        select(FaqItem, rank.label("rank"))
        .where(FaqItem.search.op("@@")(query))
        .order_by(rank.desc())
        .limit(limit)
    )
    if only_active:
        stmt = stmt.where(FaqItem.active.is_(True))

    matches: list[FaqMatch] = []
    for row, value in (await db.execute(stmt)).all():
        score = float(value or 0.0)
        if any(keyword and keyword in normalized_query for keyword in (row.keywords or [])):
            score = 1.0
        matches.append(
            FaqMatch(id=row.id, question=row.question, answer=row.answer, rank=score)
        )
    matches.sort(key=lambda match: match.rank, reverse=True)
    return matches


async def best_answer(db: AsyncSession, text: str) -> FaqMatch | None:
    """Respuesta que supera el umbral; `None` cuando no hay coincidencia y el chat
    responde con el mensaje de respaldo (AF-06). El chat no usa IA."""
    for match in await search(db, text, limit=1):
        if match.rank >= FAQ_RANK_THRESHOLD:
            return match
    return None
