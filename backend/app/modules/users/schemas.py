"""Esquemas Pydantic del módulo `users`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.modules.users.models import User


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    role: str = Field(pattern="^(admin|ejecutivo)$")
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    whatsapp_e164: str | None = Field(
        default=None, pattern=r"^\+[1-9]\d{7,14}$", max_length=16
    )
    public_email: EmailStr | None = None
    accepts_assignments: bool = True
    experience: str | None = None
    sales_goal: int | None = Field(default=None, ge=0)
    status: str | None = Field(default="activo", pattern="^(activo|bloqueado)$")


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None


class ExecutiveProfilePatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    experience: str | None = None
    whatsapp_e164: str | None = Field(default=None, max_length=20)
    public_email: EmailStr | None = None
    avatar_key: str | None = Field(default=None, max_length=255)
    accepts_assignments: bool | None = None
    sales_goal: int | None = None


class ExecutiveSelfPatch(BaseModel):
    """Autoperfil del ejecutivo (`docs/03` §4.5): nombre, foto, cargo, experiencia
    y correo público. El WhatsApp y la recepción de asignaciones solo los cambia
    el administrador (`docs/03` §3.9), por eso se rechazan aquí."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    experience: str | None = None
    public_email: EmailStr | None = None
    avatar_key: str | None = Field(default=None, max_length=255)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: str
    status: str


def user_out(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "status": user.status,
        "last_login_at": user.last_login_at,
    }


def executive_out(user: User, profile: Any, load: int | None = None) -> dict[str, Any]:
    data = user_out(user)
    data["profile"] = (
        {
            "display_name": profile.display_name,
            "job_title": profile.job_title,
            "experience": profile.experience,
            "whatsapp_e164": profile.whatsapp_e164,
            "public_email": profile.public_email,
            "avatar_key": profile.avatar_key,
            "accepts_assignments": profile.accepts_assignments,
            "sales_goal": profile.sales_goal,
        }
        if profile is not None
        else None
    )
    if load is not None:
        data["load"] = load
    return data
