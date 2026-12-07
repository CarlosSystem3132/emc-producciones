"""Esquemas de entrada de exclusión y cuentas de envío (`docs/03` §3.7, `docs/06` AF-03)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SuppressionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["email", "dominio", "telefono"]
    value: str = Field(min_length=1, max_length=254)
    reason: str | None = Field(default=None, max_length=500)


class SenderAccountPut(BaseModel):
    """`daily_cap` nulo significa sin tope diario."""

    model_config = ConfigDict(extra="forbid")

    daily_cap: int | None = Field(default=None, ge=0, le=100000)
