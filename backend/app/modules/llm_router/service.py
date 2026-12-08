"""Router de proveedores de IA, solo para el chat (`docs/04` §7, `docs/06` AF-06).

Reglas del documento:

- Se usa el primer proveedor habilitado y no pausado, en orden de `priority`.
- Ante 429, timeout (20 s) o 5xx se pasa al siguiente; tras 3 fallos seguidos el
  proveedor se pausa 5 minutos.
- La salida es JSON validado con Pydantic, un reintento y luego respuesta fija
  (la fija la decide `app.modules.chat.service`).
- Las claves viven solo en variables de entorno; los nombres de modelo son
  configuración (`llm_providers.models`), nunca código.

`litellm` se importa **de forma diferida** dentro de la llamada: el chat debe
degradar a «solo preguntas frecuentes» si la librería o el proveedor fallan, y
la API no puede depender de ella para arrancar (AF-06 «Sin IA»).

Ninguna función de este módulo confirma la sesión: quien llama decide cuándo
hacer `commit`, de modo que un turno de chat es una sola transacción.
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.llm_router.models import LlmProvider
from app.modules.llm_router.schemas import ChatReply, ProvidersPut, provider_out

#: Orden documentado de proveedores (`docs/04` §7).
PROVIDER_NAMES: tuple[str, ...] = ("gemini", "groq", "openrouter")

#: Variable de entorno de cada clave. Nunca se escribe el valor en código.
API_KEY_ENV: dict[str, str] = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

TIMEOUT_SECONDS = 20
PAUSE_AFTER_FAILURES = 3
PAUSE_MINUTES = 5
TASK = "chat"

# Fallos seguidos por proveedor. La API corre en una sola instancia sin workers
# (`AGENTS.md` regla 4), por lo que el contador vive en el proceso; la pausa sí
# se persiste en `llm_providers.paused_until`.
_failures: dict[str, int] = {}


class LlmUnavailableError(Exception):
    """No hay proveedor utilizable o la salida no se pudo validar."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def has_api_key(name: str) -> bool:
    return bool(os.environ.get(API_KEY_ENV.get(name, ""), ""))


def chat_model(row: LlmProvider) -> str | None:
    """Modelo configurado para la tarea `chat`; `None` si el admin aún no lo fija."""
    models = row.models if isinstance(row.models, dict) else {}
    model = models.get(TASK)
    return str(model).strip() if isinstance(model, str) and model.strip() else None


async def list_providers(db: AsyncSession) -> list[dict[str, Any]]:
    """Los tres proveedores documentados, en su orden (`docs/03` §3.10)."""
    rows = await _ensure_rows(db)
    return [provider_out(row, has_key=has_api_key(row.name)) for row in rows]


async def _ensure_rows(db: AsyncSession) -> list[LlmProvider]:
    """Garantiza una fila por proveedor documentado, sin tocar las existentes."""
    rows = {
        row.name: row
        for row in (await db.execute(select(LlmProvider))).scalars().all()
    }
    for position, name in enumerate(PROVIDER_NAMES):
        if name not in rows:
            row = LlmProvider(name=name, enabled=True, priority=position, models={})
            db.add(row)
            rows[name] = row
    await db.flush()
    return sorted(rows.values(), key=lambda row: (row.priority, row.name))


async def save_providers(db: AsyncSession, payload: ProvidersPut) -> list[dict[str, Any]]:
    rows = {row.name: row for row in (await _ensure_rows(db))}
    seen: set[str] = set()
    for item in payload.providers:
        if item.name in seen:
            raise ProblemError(422, "validation_error", reason="duplicated_provider")
        seen.add(item.name)
        row = rows[item.name]
        row.enabled = item.enabled
        row.priority = item.priority
        row.models = dict(item.models)
        if not item.enabled:
            row.status = "deshabilitado"
        elif row.status == "deshabilitado":
            row.status = None
    await db.flush()
    return [provider_out(row, has_key=has_api_key(row.name)) for row in rows.values()]


def _is_paused(row: LlmProvider) -> bool:
    return row.paused_until is not None and row.paused_until > utc_now()


async def select_provider(db: AsyncSession) -> LlmProvider | None:
    """Primer proveedor habilitado, sin pausa, con clave y modelo de chat."""
    for row in await _ensure_rows(db):
        if not row.enabled or _is_paused(row):
            continue
        if not has_api_key(row.name) or chat_model(row) is None:
            continue
        return row
    return None


def _note_failure(db: AsyncSession, row: LlmProvider, *, counts: bool) -> bool:
    """Registra un fallo; devuelve `True` si el proveedor quedó pausado."""
    if not counts:
        return False
    count = _failures.get(row.name, 0) + 1
    _failures[row.name] = count
    if count >= PAUSE_AFTER_FAILURES:
        row.paused_until = utc_now() + timedelta(minutes=PAUSE_MINUTES)
        row.status = "pausado"
        _failures[row.name] = 0
        return True
    return False


def _note_success(row: LlmProvider) -> None:
    _failures[row.name] = 0
    row.status = "ok"
    row.paused_until = None


async def complete(
    db: AsyncSession, *, messages: list[dict[str, str]]
) -> tuple[ChatReply, str, str, int | None]:
    """Devuelve la salida JSON validada o lanza `LlmUnavailableError`.

    Recorre los proveedores en orden. Un fallo de transporte (429, timeout, 5xx
    u otro) pasa al siguiente proveedor; una salida que no valida JSON se
    reintenta **una vez** y, si tampoco valida, se responde con el texto fijo
    (`docs/04` §7). Devuelve además el proveedor, el modelo y los tokens usados
    para el registro de la conversación.
    """
    for row in await _ensure_rows(db):
        if not row.enabled or _is_paused(row):
            continue
        if not has_api_key(row.name):
            row.status = "sin_clave"
            continue
        model = chat_model(row)
        if model is None:
            row.status = "sin_modelo"
            continue
        try:
            reply, tokens = await _validated_reply(row, model, messages)
        except _ProviderError as exc:
            if not _note_failure(db, row, counts=exc.counts_toward_pause):
                row.status = "error"
            continue
        except _InvalidOutputError:
            raise LlmUnavailableError("salida_no_valida") from None
        _note_success(row)
        return reply, row.name, model, tokens
    raise LlmUnavailableError("sin_proveedor_utilizable")


_RETRY_NOTE = (
    "Tu respuesta anterior no era un objeto JSON válido con las claves "
    "respuesta, intencion y accion_ui. Devuelve SOLO el objeto JSON."
)


async def _validated_reply(
    row: LlmProvider, model: str, messages: list[dict[str, str]]
) -> tuple[ChatReply, int | None]:
    """Llamada con un reintento de validación (`docs/04` §7)."""
    content, tokens = await _complete_once(row, model, messages)
    try:
        return ChatReply.model_validate_json(content), tokens
    except ValidationError:
        pass
    retry = [*messages, {"role": "assistant", "content": content}, {"role": "user", "content": _RETRY_NOTE}]
    content, tokens = await _complete_once(row, model, retry)
    try:
        return ChatReply.model_validate_json(content), tokens
    except ValidationError as exc:
        raise _InvalidOutputError from exc


class _InvalidOutputError(Exception):
    """La salida del proveedor no validó ni tras el reintento."""


class _ProviderError(Exception):
    def __init__(self, reason: str, *, counts_toward_pause: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.counts_toward_pause = counts_toward_pause


async def _complete_once(
    row: LlmProvider, model: str, messages: list[dict[str, str]]
) -> tuple[str, int | None]:
    """Una llamada al proveedor. Errores 429, timeout y 5xx cuentan para la pausa."""
    try:
        from litellm import acompletion  # importación diferida: ver docstring del módulo
    except ImportError as exc:  # pragma: no cover - dependencia opcional en desarrollo
        raise _ProviderError("litellm_no_disponible", counts_toward_pause=False) from exc

    try:
        response = await acompletion(
            model=f"{row.name}/{model}",
            messages=messages,
            timeout=TIMEOUT_SECONDS,
        )
    except Exception as exc:  # litellm expone el error del proveedor tal cual
        status = getattr(exc, "status_code", None)
        counts = status in (429, 500, 502, 503, 504) or status is None
        raise _ProviderError(f"error_{status or 'desconocido'}", counts_toward_pause=counts) from exc

    choice = (getattr(response, "choices", None) or [None])[0]
    message = getattr(choice, "message", None)
    content = (getattr(message, "content", None) or "").strip()
    if not content:
        raise _ProviderError("respuesta_vacia", counts_toward_pause=False)
    usage = getattr(response, "usage", None)
    tokens = getattr(usage, "total_tokens", None)
    return content, int(tokens) if isinstance(tokens, (int, float)) else None


async def test_provider(db: AsyncSession, provider_id: int) -> dict[str, Any]:
    """«Probar conexión» (`docs/03` §3.10): un saludo mínimo al proveedor."""
    row = await db.get(LlmProvider, provider_id)
    if row is None:
        raise ProblemError(404, "not_found", entity="llm_provider")
    if not has_api_key(row.name):
        row.status = "sin_clave"
        return {"id": row.id, "name": row.name, "ok": False, "detail": "sin_clave"}
    model = chat_model(row)
    if model is None:
        row.status = "sin_modelo"
        return {"id": row.id, "name": row.name, "ok": False, "detail": "sin_modelo"}
    try:
        content, _tokens = await _complete_once(
            row, model, [{"role": "user", "content": "Responde solo con la palabra: ok"}]
        )
    except _ProviderError as exc:
        row.status = "error"
        return {"id": row.id, "name": row.name, "ok": False, "detail": exc.reason}
    _note_success(row)
    return {"id": row.id, "name": row.name, "ok": True, "detail": content[:120]}
