"""Modelo ORM del módulo `templates`: Plantillas y versiones; publicar = aprobar (docs/04 §1.4)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

TEMPLATE_KINDS = (
    "constancia",
    "invitacion",
    "invitacion_comercial",
    "propuesta",
    "contrato",
    "nutricion",
)


class Layout(Base):
    """Registro de temas (`docs/04` §1.4, tabla `layouts`).

    Se mantiene en el metadata aunque la API no lo consulte todavía: `themes`
    se administra desde `settings` (`docs/03` §3.6) y sin este mapeo la revisión
    automática de Alembic propondría eliminar la tabla documentada.
    """

    __tablename__ = "layouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    theme: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Template(Base):
    __tablename__ = "templates"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('constancia', 'invitacion', 'invitacion_comercial', 'propuesta',"
            " 'contrato', 'nutricion')",
            name="kind",
        ),
        CheckConstraint("channel IN ('pdf', 'correo_texto')", name="channel"),
        CheckConstraint("status IN ('borrador', 'activa', 'archivada')", name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    layout_ref: Mapped[str | None] = mapped_column(String(120))
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="borrador")
    current_version_id: Mapped[int | None] = mapped_column(Integer)


class TemplateVersion(Base):
    """Publicar una versión = aprobarla (`AGENTS.md` regla 8)."""

    __tablename__ = "template_versions"
    __table_args__ = (
        UniqueConstraint("template_id", "version", name="uq_template_versions_template_id_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("templates.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    subject: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    variables_used: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
