"""Esquemas Pydantic del módulo `settings`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SettingsPut(BaseModel):
    value: Any


class RubroCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    priority: int = 0
    active: bool = True


class RubroPatch(BaseModel):
    """Edición parcial: nombre, orden (`priority`) o activación (`docs/03` §3.12)."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    priority: int | None = None
    active: bool | None = None


class EventPut(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    event_date: str | None = Field(default=None, max_length=50)
    venue: str | None = Field(default=None, max_length=200)
    goals: dict[str, Any] | None = None
