"""Modelo ORM del módulo `documents`: Documentos generados desde plantillas (docs/04 §1.4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.clock import utc_now
from app.core.db import Base
from app.modules.templates.models import TEMPLATE_KINDS

DOCUMENT_KINDS = TEMPLATE_KINDS


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('constancia', 'invitacion', 'invitacion_comercial', 'propuesta',"
            " 'contrato', 'nutricion')",
            name="kind",
        ),
        CheckConstraint("status IN ('generado', 'enviado', 'anulado')", name="status"),
        CheckConstraint("created_by_kind IN ('usuario', 'sistema')", name="created_by_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    template_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("template_versions.id", ondelete="SET NULL")
    )
    data_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    edited_blocks: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="generado")
    file_key: Mapped[str | None] = mapped_column(String(255))
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    created_by_kind: Mapped[str] = mapped_column(String(20), nullable=False, default="usuario")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
