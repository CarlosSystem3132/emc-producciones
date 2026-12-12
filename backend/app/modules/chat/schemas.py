"""Esquemas del módulo `chat` (`docs/03` §1.4, §3.10; `docs/04` §6.1 y §6.3)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.chat.models import ChatMessage, Conversation

#: Sugerencias rápidas del widget (`docs/03` §1.4).
SUGGESTIONS: tuple[str, ...] = (
    "Precios",
    "Paquetes",
    "Ver plano",
    "Hablar con un ejecutivo",
)

#: Tope duro de la caja de texto; el límite operativo es `chat.config.limites`.
MAX_MESSAGE_CHARS = 2000


class ChatIn(BaseModel):
    """Mensaje del visitante; la sesión es anónima (`docs/06` AF-06)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    session_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class ChatOut(BaseModel):
    """Respuesta validada del chat: `{respuesta, intencion, accion_ui}` (AF-06)."""

    model_config = ConfigDict(extra="forbid")

    respuesta: str
    intencion: str
    accion_ui: str
    conversation_id: int
    derivada: bool
    sugerencias: list[str] = Field(default_factory=lambda: list(SUGGESTIONS))


class ChatLimites(BaseModel):
    """Límites operativos del chat (`docs/03` §1.4: caja de 500 caracteres;
    `docs/06` AF-06: 20 mensajes por IP cada 10 minutos).
    """

    model_config = ConfigDict(extra="forbid")

    max_caracteres: int = Field(default=500, ge=50, le=MAX_MESSAGE_CHARS)
    mensajes_por_ip: int = Field(default=20, ge=1, le=200)
    ventana_minutos: int = Field(default=10, ge=1, le=240)


class ChatConfig(BaseModel):
    """Contenido de `organization_settings['chat.config']` (`docs/04` §1.1).

    El chat es solo preguntas frecuentes (`docs/04` §7): sin prompt, sin reglas
    de asistente y sin proveedores. El único texto configurable es el mensaje
    de respaldo cuando no hay coincidencia en el FAQ.
    """

    model_config = ConfigDict(extra="forbid")

    limites: ChatLimites = Field(default_factory=ChatLimites)
    mensaje_sin_ia: str = (
        "En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará"
    )


class ToLeadIn(BaseModel):
    """Datos que el administrador registra al «Convertir en lead» (§3.10).

    Son los cinco campos del formulario público (`docs/03` §1.2); el resto de
    datos los completa el ejecutivo al contactar al cliente.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    empresa: str = Field(min_length=2, max_length=150)
    correo: str = Field(min_length=3, max_length=254)
    rubro: str = Field(min_length=1, max_length=80)
    pais: str = Field(pattern="^(Bolivia|Perú|Brasil|Argentina|Otro)$")
    whatsapp: str = Field(min_length=5, max_length=32)

    @field_validator("correo")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.strip().lower()


def conversation_out(row: Conversation, *, mensajes: int = 0, ultimo: str = "") -> dict[str, Any]:
    """Fila de la lista de conversaciones (`docs/03` §3.10)."""
    return {
        "id": row.id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "intent": row.intent,
        "status": row.status,
        "lead_id": row.lead_id,
        "lead_code": None,
        "mensajes": mensajes,
        "ultimo": ultimo[:200],
    }


def message_out(row: ChatMessage) -> dict[str, Any]:
    """Mensaje de la transcripción (`docs/03` §3.10)."""
    return {
        "id": row.id,
        "role": row.role,
        "content": row.content,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
