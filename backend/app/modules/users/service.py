"""Administración de usuarios y ejecutivos (`docs/05` §3.4)."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.auth.models import RefreshToken
from app.modules.users.models import ExecutiveProfile, User
from app.modules.users.models import ROLES, STATUSES
from app.core.security import hash_password
from app.modules.audit import service as audit_service
from app.modules.assignment.service import mark_for_reassignment

PASSWORD_LENGTH = 12


def generate_temp_password() -> str:
    return secrets.token_urlsafe(PASSWORD_LENGTH)[:PASSWORD_LENGTH]


async def create_user(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    role: str,
    actor_user_id: int | None,
    password: str | None = None,
    display_name: str | None = None,
    job_title: str | None = None,
    whatsapp_e164: str | None = None,
    public_email: str | None = None,
    accepts_assignments: bool = True,
) -> tuple[User, str]:
    """Crea la cuenta con contraseña temporal (`docs/05` §3.4). Devuelve (usuario, contraseña)."""
    if role not in ROLES:
        raise ProblemError(422, "validation_error", reason="unknown_role")
    temp_password = password or generate_temp_password()
    user = User(
        email=email,
        password_hash=hash_password(temp_password),
        full_name=full_name,
        role=role,
        status="activo",
        must_change_password=True,
    )
    db.add(user)
    await db.flush()

    if role == "ejecutivo":
        db.add(
            ExecutiveProfile(
                user_id=user.id,
                display_name=display_name or full_name,
                job_title=job_title,
                whatsapp_e164=whatsapp_e164,
                public_email=public_email,
                accepts_assignments=accepts_assignments,
            )
        )
    audit_service.record(
        db, action="usuario_creado", entity="user", entity_id=user.id,
        actor_user_id=actor_user_id, diff={"role": role, "email": email},
    )
    await db.commit()
    await db.refresh(user)
    return user, temp_password


async def set_user_status(
    db: AsyncSession,
    user: User,
    *,
    status: str,
    actor_user_id: int | None,
) -> User:
    """Cambia el estado. Bloquear o desactivar marca sus oportunidades para
    reasignar y alerta al administrador (`docs/04` §3.6)."""
    if status not in STATUSES:
        raise ProblemError(422, "validation_error", reason="unknown_status")

    previous = user.status
    user.status = status
    audit_service.record(
        db, action=f"usuario_{status}", entity="user", entity_id=user.id,
        actor_user_id=actor_user_id, diff={"from": previous, "to": status},
    )
    if status in ("bloqueado", "inactivo"):
        await mark_for_reassignment(db, user.id, by_user=actor_user_id)
    await db.commit()
    return user


async def reset_password(db: AsyncSession, user: User, *, actor_user_id: int | None) -> str:
    """Restablece con contraseña temporal y revoca las sesiones abiertas."""
    temp_password = generate_temp_password()
    user.password_hash = hash_password(temp_password)
    user.must_change_password = True
    user.failed_logins = 0
    user.locked_until = None

    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    audit_service.record(
        db, action="password_restablecida", entity="user", entity_id=user.id,
        actor_user_id=actor_user_id,
    )
    await db.commit()
    return temp_password
