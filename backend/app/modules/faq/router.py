"""Rutas HTTP del módulo `faq` (`docs/04` §6.3: «CRUD /faq»).

Solo administrador (`docs/04` §5). El botón «Probar» de `docs/03` §3.10
comprueba si una pregunta de ejemplo resuelve en esa entrada.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.modules.faq import service as faq_service
from app.modules.faq.models import FaqItem
from app.modules.faq.schemas import FaqCreate, FaqPatch, FaqTestIn, faq_out
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-chat-faq"])

AdminUser = Depends(require_roles("admin"))


@admin_router.get("/faq")
async def admin_list_faq(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await faq_service.list_items(db, cursor, limit)


@admin_router.post("/faq", status_code=201)
async def admin_create_faq(
    payload: FaqCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await faq_service.create_item(db, payload)


@admin_router.patch("/faq/{faq_id}")
async def admin_patch_faq(
    faq_id: int, payload: FaqPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await faq_service.update_item(db, faq_id, payload)


@admin_router.delete("/faq/{faq_id}", status_code=204)
async def admin_delete_faq(faq_id: int, db: DbSession, user: User = AdminUser) -> None:
    await faq_service.delete_item(db, faq_id)


@admin_router.post("/faq/{faq_id}/test")
async def admin_test_faq(
    faq_id: int, payload: FaqTestIn, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Probar» (`docs/03` §3.10): ¿resuelve esta entrada la pregunta de ejemplo?"""
    item = await db.get(FaqItem, faq_id)
    if item is None:
        raise ProblemError(404, "not_found", entity="faq")
    matches = await faq_service.search(db, payload.question, limit=5, only_active=False)
    rank = next((match.rank for match in matches if match.id == faq_id), 0.0)
    return {
        "id": faq_id,
        "matched": bool(matches) and matches[0].id == faq_id,
        "rank": rank,
        "answer": item.answer,
        "best": faq_out(item) if matches and matches[0].id == faq_id else (
            {"id": matches[0].id, "question": matches[0].question} if matches else None
        ),
    }
