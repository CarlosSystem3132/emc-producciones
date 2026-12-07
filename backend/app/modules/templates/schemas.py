"""Esquemas de entrada del módulo `templates` (`docs/04` §1.4, `docs/03` §3.6)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TemplateKind = Literal[
    "constancia",
    "invitacion",
    "invitacion_comercial",
    "propuesta",
    "contrato",
    "nutricion",
]
TemplateChannel = Literal["pdf", "correo_texto"]


class TemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: TemplateKind
    name: str = Field(min_length=1, max_length=120)
    channel: TemplateChannel
    layout_ref: str | None = Field(default=None, max_length=120)
    is_default: bool = False


class TemplateVersionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str | None = Field(default=None, max_length=200)
    body: dict[str, Any] | list[Any]
    variables_used: list[str] = Field(default_factory=list, max_length=100)


class TemplatePublish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: int = Field(gt=0)
