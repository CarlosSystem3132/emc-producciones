"""Modelo ORM del módulo `assignment`: reparto equitativo entre ejecutivos (`docs/04` §3)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.core.db import Base


class AssignmentHistory(Base):
    __tablename__ = "assignment_history"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('auto', 'manual', 'reasignacion_masiva', 'bloqueo_ejecutivo')", name="reason"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    from_executive: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    to_executive: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    by_user: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Momento de la selección; alimenta el cursor rotativo (`docs/04` §3).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
