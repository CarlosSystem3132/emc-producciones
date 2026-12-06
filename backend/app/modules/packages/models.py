"""Modelo ORM del módulo `packages`: Paquetes comerciales; el paquete reemplaza el precio del stand
(docs/04 §1.8)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

PACKAGE_APPLIES_TO = ("interior", "exterior", "ambos")


class Package(Base):
    """Un paquete = un stand: el precio reemplaza al del stand, nunca se suma (`docs/04` §1.8)."""

    __tablename__ = "packages"
    __table_args__ = (
        CheckConstraint("applies_to IN ('interior', 'exterior', 'ambos')", name="applies_to"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="$us")
    benefits: Mapped[list[Any] | None] = mapped_column(JSONB)
    applies_to: Mapped[str] = mapped_column(String(20), nullable=False, default="ambos")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
