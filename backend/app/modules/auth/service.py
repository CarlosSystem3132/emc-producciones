"""Servicio de cuentas: autenticación, bloqueo y rotación de refresco.

Reglas de `docs/04` §8: Argon2id, bloqueo de 15 minutos tras 5 intentos
fallidos, refresco rotativo y cambio de contraseña en el primer ingreso.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    AuthError,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import RefreshToken
from app.modules.users.models import STATUS_ACTIVO, STATUS_BLOQUEADO, STATUS_INACTIVO, User

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15

# Hash de referencia para igualar el coste cuando el correo no existe.
_DUMMY_HASH = hash_password("emc-dummy-password-timing")


def _now() -> datetime:
    return datetime.now(UTC)


class LoginDeniedError(Exception):
    """Login rechazado; `code` es el código de error estable para la interfaz."""

    def __init__(self, status_code: int, code: str) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    user = await get_user_by_email(session, email)
    if user is None:
        # Se verifica un hash de referencia para no revelar la existencia del correo.
        verify_password(_DUMMY_HASH, password)
        raise LoginDeniedError(401, "invalid_credentials")

    now = _now()
    if user.locked_until is not None and user.locked_until > now:
        raise LoginDeniedError(403, "account_locked")
    if user.status == STATUS_BLOQUEADO:
        raise LoginDeniedError(403, "account_blocked")
    if user.status == STATUS_INACTIVO:
        raise LoginDeniedError(403, "account_inactive")

    if not verify_password(user.password_hash, password):
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILED_LOGINS:
            user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
        await session.commit()
        raise LoginDeniedError(401, "invalid_credentials")

    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    await session.commit()
    return user


async def issue_tokens(
    session: AsyncSession,
    user: User,
    user_agent: str | None,
    ip: str | None,
) -> tuple[str, int, str]:
    """Crea el par de tokens. Devuelve (access_token, expires_in, refresh_token crudo)."""
    settings = get_settings()
    access = create_access_token(user.id, user.role)
    raw_refresh, token_hash = generate_refresh_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=_now() + timedelta(days=settings.refresh_days),
            user_agent=(user_agent or "")[:255] or None,
            ip=(ip or "")[:45] or None,
        )
    )
    await session.commit()
    return access, settings.jwt_access_minutes * 60, raw_refresh


async def rotate_refresh(session: AsyncSession, raw_token: str) -> tuple[User, str, int, str]:
    """Rotación del refresco: revoca el usado y emite uno nuevo.

    Devuelve (user, access_token, expires_in, nuevo refresh crudo).
    """
    token_hash = hash_refresh_token(raw_token)
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    refresh = result.scalar_one_or_none()
    now = _now()
    if refresh is None or refresh.revoked_at is not None or refresh.expires_at <= now:
        raise AuthError("invalid_refresh_token")

    user = await session.get(User, refresh.user_id)
    if user is None or user.status != STATUS_ACTIVO:
        raise AuthError("invalid_refresh_token")

    refresh.revoked_at = now
    access, expires_in, new_raw = await issue_tokens(session, user, refresh.user_agent, refresh.ip)
    return user, access, expires_in, new_raw


async def revoke_refresh(session: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    refresh = result.scalar_one_or_none()
    if refresh is not None and refresh.revoked_at is None:
        refresh.revoked_at = _now()
        await session.commit()


async def change_password(
    session: AsyncSession,
    user: User,
    current_password: str,
    new_password: str,
    keep_refresh_raw: str | None,
) -> None:
    if not verify_password(user.password_hash, current_password):
        raise LoginDeniedError(401, "invalid_credentials")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False

    # Se revocan todas las sesiones salvo la que realiza el cambio.
    keep_hash = hash_refresh_token(keep_refresh_raw) if keep_refresh_raw else None
    result = await session.execute(select(RefreshToken).where(RefreshToken.user_id == user.id))
    for refresh in result.scalars():
        if refresh.token_hash == keep_hash or refresh.revoked_at is not None:
            continue
        refresh.revoked_at = _now()
    await session.commit()
