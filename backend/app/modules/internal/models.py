"""Modelo ORM para registrar ejecuciones de las tareas programadas y de n8n (`docs/06`)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class AutomationRun(Base):
    """Registro idempotente de tareas del backend y workflows de n8n (`docs/06` §0)."""

    __tablename__ = "automation_runs"
    __table_args__ = (CheckConstraint("status IN ('ok', 'error')", name="status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detail: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
