"""Modelo ORM del módulo `users`: Usuarios, ejecutivos y sus perfiles (docs/04 §1.1)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, true
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


ROLE_ADMIN = "admin"
ROLE_EJECUTIVO = "ejecutivo"
ROLES = (ROLE_ADMIN, ROLE_EJECUTIVO)

STATUS_ACTIVO = "activo"
STATUS_BLOQUEADO = "bloqueado"
STATUS_INACTIVO = "inactivo"
STATUSES = (STATUS_ACTIVO, STATUS_BLOQUEADO, STATUS_INACTIVO)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'ejecutivo')", name="role"),
        CheckConstraint("status IN ('activo', 'bloqueado', 'inactivo')", name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=STATUS_ACTIVO
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=true()
    )
    failed_logins: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExecutiveProfile(Base):
    """Perfil público del ejecutivo (reparto y WhatsApp)."""

    __tablename__ = "executive_profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(120))
    experience: Mapped[str | None] = mapped_column(Text)
    whatsapp_e164: Mapped[str | None] = mapped_column(String(20))
    public_email: Mapped[str | None] = mapped_column(String(254))
    avatar_key: Mapped[str | None] = mapped_column(String(255))
    accepts_assignments: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sales_goal: Mapped[int | None] = mapped_column(Integer)
