"""Rutas HTTP del módulo `chat` (`docs/04` §6.1 y §6.3).

Público: `POST /v1/public/chat` (AF-06). Administrador: «Chat y FAQ» de
`docs/03` §3.10 (preguntas frecuentes y conversaciones). El chat es solo FAQ:
la configuración se reduce a los límites y al mensaje de respaldo.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.core.deps import DbSession, client_ip, require_roles
from app.modules.chat import service as chat_service
from app.modules.chat.schemas import ChatConfig, ChatIn, ToLeadIn
from app.modules.users.models import User

public_router = APIRouter(prefix="/v1/public", tags=["publico-chat"])
admin_router = APIRouter(prefix="/v1/admin", tags=["admin-chat-faq"])

AdminUser = Depends(require_roles("admin"))


@public_router.post("/chat")
async def public_chat(payload: ChatIn, request: Request, db: DbSession) -> dict[str, Any]:
    """Mensaje del chat; devuelve `{respuesta, intencion, accion_ui}` (AF-06)."""
    return await chat_service.handle_message(
        db, payload=payload, ip=client_ip(request)
    )


@admin_router.get("/chat/config")
async def admin_get_chat_config(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    return (await chat_service.load_config(db)).model_dump()


@admin_router.put("/chat/config")
async def admin_put_chat_config(
    payload: ChatConfig, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await chat_service.save_config(db, payload, user.id)


@admin_router.get("/conversations")
async def admin_list_conversations(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await chat_service.list_conversations(db, cursor, limit)


@admin_router.get("/conversations/{conversation_id}")
async def admin_get_conversation(
    conversation_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await chat_service.get_conversation(db, conversation_id)


@admin_router.post("/conversations/{conversation_id}/to-lead", status_code=201)
async def admin_conversation_to_lead(
    conversation_id: int, payload: ToLeadIn, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Convertir en lead» (`docs/03` §3.10) con los datos que registra el admin."""
    return await chat_service.convert_to_lead(db, user.id, conversation_id, payload)
