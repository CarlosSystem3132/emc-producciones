"""Esquemas de entrada del módulo `documents` (`docs/03` §3.7.1, `docs/06` AF-05)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BlockEditIn(BaseModel):
    """Edición de un bloque no bloqueado (`docs/07` §6)."""

    model_config = ConfigDict(extra="forbid")

    id: Any
    contenido: str = Field(max_length=20000)


class DocumentLineIn(BaseModel):
    """Línea de stand: un paquete opcional que **reemplaza** el precio (`docs/04` §1.8)."""

    model_config = ConfigDict(extra="forbid")

    stand_id: int = Field(gt=0)
    package_id: int | None = Field(default=None, gt=0)
    discount_pct: Decimal | None = Field(default=None, ge=0, le=100)
    final_price: Decimal | None = Field(default=None, ge=0)


class DocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_id: int = Field(gt=0)
    company_id: int = Field(gt=0)
    contact_id: int | None = Field(default=None, gt=0)
    lead_id: int | None = Field(default=None, gt=0)
    lines: list[DocumentLineIn] = Field(default_factory=list, max_length=3)
    edited_blocks: list[BlockEditIn] = Field(default_factory=list, max_length=50)
