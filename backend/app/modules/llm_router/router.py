"""Rutas HTTP del módulo `llm_router` (`docs/04` §6.3).

Solo administrador (`docs/04` §5): «Asistente IA» de `docs/03` §3.10.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.deps import DbSession, require_roles
from app.modules.llm_router import service as llm_service
from app.modules.llm_router.schemas import ProvidersPut
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-chat-faq"])

AdminUser = Depends(require_roles("admin"))


@admin_router.get("/llm/providers")
async def admin_list_providers(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    return {"items": await llm_service.list_providers(db)}


@admin_router.put("/llm/providers")
async def admin_put_providers(
    payload: ProvidersPut, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """Orden, habilitación y modelos de los proveedores (`docs/04` §7)."""
    items = await llm_service.save_providers(db, payload)
    await db.commit()
    return {"items": items}


@admin_router.post("/llm/providers/{provider_id}/test")
async def admin_test_provider(
    provider_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    result = await llm_service.test_provider(db, provider_id)
    await db.commit()
    return result
