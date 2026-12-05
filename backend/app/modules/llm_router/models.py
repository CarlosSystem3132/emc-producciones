"""Modelo ORM del módulo `llm_router`: Router de proveedores de IA, solo para el chat (docs/04 §7)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class LlmProvider(Base):
    __tablename__ = "llm_providers"
    __table_args__ = (CheckConstraint("name IN ('gemini', 'groq', 'openrouter')", name="name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    models: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    status: Mapped[str | None] = mapped_column(String(20))
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
