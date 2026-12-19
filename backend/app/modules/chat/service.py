"""Chat público y panel «Chat y FAQ» (AF-06, `docs/06`; `docs/03` §1.4 y §3.10).

El chat es **solo preguntas frecuentes, sin IA** (`docs/01` §3 excluye cualquier
agente de IA; `docs/04` §7). Orden de respuesta (AF-06):

1. Preguntas frecuentes: búsqueda de texto completo en español (`faq.service`).
2. Sin coincidencia: texto fijo configurado por el administrador
   (`chat.config.mensaje_sin_ia`), con «Déjanos tus datos» (`abrir_formulario`).

El chat solo recibe información pública, nunca datos de clientes; no crea leads
ni bloquea stands por sí mismo. La conversación se vincula al lead cuando el
administrador usa «Convertir en lead» (§3.10).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.core.public_guard import check_chat_rate_limit
from app.modules.chat.models import ChatMessage, Conversation
from app.modules.chat.schemas import (
    ChatConfig,
    ChatIn,
    ChatOut,
    ToLeadIn,
    conversation_out,
    message_out,
)
from app.modules.faq import service as faq_service
from app.modules.leads.models import Lead
from app.modules.settings import service as settings_service

#: Acciones de interfaz que entregan la conversación a una persona (`docs/03` §1.4).
DERIVED_ACTIONS = frozenset({"abrir_formulario", "hablar_ejecutivo"})

#: Días que se conserva una conversación antes de la limpieza de `daily`.
CHAT_RETENTION_DAYS = 90


async def load_config(db: AsyncSession) -> ChatConfig:
    """`chat.config` con sus valores por defecto (`docs/04` §1.1)."""
    raw = await settings_service.get_setting(db, "chat.config")
    return ChatConfig.model_validate(raw if isinstance(raw, dict) else {})


async def save_config(db: AsyncSession, payload: ChatConfig, user_id: int | None) -> dict[str, Any]:
    value = payload.model_dump()
    await settings_service.put_setting(db, "chat.config", value, user_id)
    return value


# ---------------------------------------------------------------------------
# Conversación pública (`docs/04` §6.1: POST /v1/public/chat)
# ---------------------------------------------------------------------------


async def handle_message(
    db: AsyncSession, *, payload: ChatIn, ip: str | None
) -> dict[str, Any]:
    config = await load_config(db)
    check_chat_rate_limit(
        ip,
        attempts=config.limites.mensajes_por_ip,
        window_seconds=config.limites.ventana_minutos * 60,
    )
    if len(payload.message) > config.limites.max_caracteres:
        raise ProblemError(422, "validation_error", reason="message_too_long")

    conversation = await _open_conversation(db, payload.session_id)

    # AF-06: solo preguntas frecuentes. Sin coincidencia, texto fijo.
    answer = await faq_service.best_answer(db, payload.message)
    if answer is not None:
        reply, intent, action = answer.answer, "faq", "ninguna"
    else:
        reply, intent, action = config.mensaje_sin_ia, "otro", "abrir_formulario"

    db.add(
        ChatMessage(
            conversation_id=conversation.id, role="usuario", content=payload.message
        )
    )
    db.add(
        ChatMessage(conversation_id=conversation.id, role="asistente", content=reply)
    )
    conversation.intent = intent
    if action in DERIVED_ACTIONS and conversation.status == "abierta":
        conversation.status = "derivada"
    await db.commit()

    return ChatOut(
        respuesta=reply,
        intencion=intent,
        accion_ui=action,
        conversation_id=conversation.id,
        derivada=conversation.status == "derivada",
    ).model_dump()


async def _open_conversation(db: AsyncSession, session_id: str) -> Conversation:
    """Conversación vigente de la sesión; «Nueva conversación» = otro `session_id`."""
    conversation = (
        await db.execute(
            select(Conversation)
            .where(Conversation.session_id == session_id)
            .order_by(Conversation.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if conversation is not None and conversation.status != "cerrada":
        return conversation
    conversation = Conversation(session_id=session_id, status="abierta")
    db.add(conversation)
    await db.flush()
    return conversation


# ---------------------------------------------------------------------------
# Panel «Chat y FAQ» (`docs/03` §3.10, `docs/04` §6.3)
# ---------------------------------------------------------------------------


async def list_conversations(
    db: AsyncSession, cursor: int | None, limit: int | None
) -> dict[str, Any]:
    from app.core.pagination import clamp_limit, page_dict

    page_size = clamp_limit(limit)
    stmt = select(Conversation).order_by(Conversation.id.desc())
    if cursor is not None:
        stmt = stmt.where(Conversation.id < cursor)
    rows = list((await db.execute(stmt.limit(page_size + 1))).scalars())
    next_cursor = rows[page_size - 1].id if len(rows) > page_size else None
    rows = rows[:page_size]

    counts = await _message_counts(db, [row.id for row in rows])
    items = [
        conversation_out(
            row,
            mensajes=counts.get(row.id, {}).get("mensajes", 0),
            ultimo=counts.get(row.id, {}).get("ultimo", ""),
        )
        for row in rows
    ]
    lead_codes = await _lead_codes(db, [row.lead_id for row in rows if row.lead_id])
    for item, row in zip(items, rows, strict=True):
        item["lead_code"] = lead_codes.get(row.lead_id) if row.lead_id else None
    return page_dict(items, next_cursor)


async def _message_counts(db: AsyncSession, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(
                ChatMessage.conversation_id,
                func.count(ChatMessage.id),
                func.max(ChatMessage.id),
            )
            .where(ChatMessage.conversation_id.in_(ids))
            .group_by(ChatMessage.conversation_id)
        )
    ).all()
    last_ids = [last_id for _conversation_id, _count, last_id in rows if last_id is not None]
    last_contents = {
        row.id: row.content
        for row in (
            await db.execute(select(ChatMessage).where(ChatMessage.id.in_(last_ids)))
        ).scalars()
    }
    counts: dict[int, dict[str, Any]] = {}
    for conversation_id, count, last_id in rows:
        counts[conversation_id] = {
            "mensajes": count,
            "ultimo": last_contents.get(last_id, "") if last_id is not None else "",
        }
    return counts


async def _lead_codes(db: AsyncSession, lead_ids: list[int]) -> dict[int, str]:
    if not lead_ids:
        return {}
    rows = await db.execute(select(Lead.id, Lead.code).where(Lead.id.in_(lead_ids)))
    return {lead_id: code for lead_id, code in rows.all()}


async def get_conversation(db: AsyncSession, conversation_id: int) -> dict[str, Any]:
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None:
        raise ProblemError(404, "not_found", entity="conversation")
    messages = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.id.asc())
        )
    ).scalars().all()
    counts = await _message_counts(db, [conversation_id])
    payload = conversation_out(
        conversation,
        mensajes=counts.get(conversation_id, {}).get("mensajes", 0),
        ultimo=counts.get(conversation_id, {}).get("ultimo", ""),
    )
    payload["lead_code"] = (
        (await db.execute(select(Lead.code).where(Lead.id == conversation.lead_id))).scalar_one_or_none()
        if conversation.lead_id
        else None
    )
    payload["messages"] = [message_out(row) for row in messages]
    return payload


async def convert_to_lead(
    db: AsyncSession, user_id: int, conversation_id: int, payload: ToLeadIn
) -> dict[str, Any]:
    """«Convertir en lead» (`docs/03` §3.10): registra los datos que deja el admin.

    Reutiliza el alta de la solicitud pública (AF-01) sin stands, de modo que la
    detección de duplicados, la asignación equitativa y las notificaciones son
    exactamente las mismas. El origen es `chat` (`docs/04` §1.3).
    """
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None:
        raise ProblemError(404, "not_found", entity="conversation")
    if conversation.lead_id is not None:
        raise ProblemError(409, "already_processed", entity="conversation")

    from app.modules.leads.service import create_web_request

    result = await create_web_request(
        db,
        payload={
            "empresa": payload.empresa,
            "correo": payload.correo,
            "rubro": payload.rubro,
            "pais": payload.pais,
            "whatsapp": payload.whatsapp,
            "conversation_id": conversation_id,
        },
        idempotency_key=None,
        origin="chat",
        created_by=user_id,
    )
    return result


async def purge_old_sessions(db: AsyncSession, *, days: int = CHAT_RETENTION_DAYS) -> int:
    """Elimina las sesiones de chat antiguas (limpieza de `daily`, `docs/06` AF-02).

    Los mensajes caen con la cascada de `conversations` (`docs/04` §1.5).
    Devuelve la cantidad de conversaciones eliminadas.
    """
    cutoff = utc_now() - timedelta(days=days)
    purged = (
        await db.execute(
            delete(Conversation)
            .where(Conversation.updated_at < cutoff)
            .returning(Conversation.id)
        )
    ).scalars().all()
    await db.commit()
    return len(purged)
