"""Esquemas del módulo `llm_router` (`docs/04` §7)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.llm_router.models import LlmProvider

ProviderName = Literal["gemini", "groq", "openrouter"]


class ProviderPut(BaseModel):
    """Orden, habilitación y modelos de un proveedor (`docs/03` §3.10)."""

    model_config = ConfigDict(extra="forbid")

    name: ProviderName
    enabled: bool
    priority: int = Field(ge=0, le=99)
    #: Nombres de modelo por tarea; son configuración, nunca código (`docs/04` §7).
    models: dict[str, str] = Field(default_factory=dict)


class ProvidersPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: list[ProviderPut] = Field(min_length=1, max_length=3)


def provider_out(row: LlmProvider, *, has_key: bool) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "enabled": row.enabled,
        "priority": row.priority,
        "models": dict(row.models or {}),
        "status": row.status,
        "paused_until": row.paused_until.isoformat() if row.paused_until else None,
        "has_key": has_key,
    }


class ChatReply(BaseModel):
    """Salida JSON del agente de chat, validada con Pydantic (`docs/04` §7)."""

    model_config = ConfigDict(extra="forbid")

    respuesta: str = Field(min_length=1, max_length=600)
    intencion: Literal[
        "precios", "paquetes", "disponibilidad", "evento", "contacto", "otro"
    ]
    accion_ui: Literal[
        "abrir_formulario", "ver_plano", "ver_paquetes", "hablar_ejecutivo", "ninguna"
    ]
