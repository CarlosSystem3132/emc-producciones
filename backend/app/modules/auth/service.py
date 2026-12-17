"""Servicio de cuentas: autenticación, bloqueo y rotación de refresco.

Reglas de `docs/04` §8: Argon2id, bloqueo de 15 minutos tras 5 intentos
fallidos y refresco rotativo.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.security import (
    AuthError,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.users.models import STATUS_ACTIVO, STATUS_BLOQUEADO, STATUS_INACTIVO, User

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
# Vigencia del enlace de restablecimiento (`docs/03` §2).
RESET_TOKEN_MINUTES = 30

# Hash de referencia para igualar el coste cuando el correo no existe.
_DUMMY_HASH = hash_password("emc-dummy-password-timing")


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

    now = utc_now()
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
            expires_at=utc_now() + timedelta(days=settings.refresh_days),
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
    now = utc_now()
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
        refresh.revoked_at = utc_now()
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
    # Se revocan todas las sesiones salvo la que realiza el cambio.
    keep_hash = hash_refresh_token(keep_refresh_raw) if keep_refresh_raw else None
    result = await session.execute(select(RefreshToken).where(RefreshToken.user_id == user.id))
    for refresh in result.scalars():
        if refresh.token_hash == keep_hash or refresh.revoked_at is not None:
            continue
        refresh.revoked_at = utc_now()
    await session.commit()


# ---------------------------------------------------------------------------
# Recuperación de contraseña (`docs/03` §2)
# ---------------------------------------------------------------------------


async def request_password_reset(session: AsyncSession, email: str) -> None:
    """Solicita la recuperación de contraseña.

    Responde igual exista o no el correo (mensaje neutro, `docs/03` §2). La
    petición válida deja un token de un solo uso y encola el correo con el
    enlace de restablecimiento.
    """
    user = await get_user_by_email(session, email.strip().lower())
    if user is None or user.status != STATUS_ACTIVO:
        return

    now = utc_now()
    raw, token_hash = generate_refresh_token()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(minutes=RESET_TOKEN_MINUTES),
            created_at=now,
        )
    )
    await session.flush()

    from app.modules.outbound import service as outbound_service

    # Enlace absoluto: `panel_url` o, en su defecto, el sitio público + /panel
    # (un enlace relativo en el correo no funciona desde el buzón, `docs/09` §20).
    settings = get_settings()
    base = (settings.panel_url or "").rstrip("/")
    if not base and settings.public_site_url:
        base = f"{settings.public_site_url.rstrip('/')}/panel"
    link = f"{base}/?reset_token={raw}" if base else f"/?reset_token={raw}"
    await outbound_service.enqueue(
        session,
        kind="interno",
        to_address=user.email,
        subject="Restablecimiento de contraseña",
        body=(
            "Recibimos una solicitud para restablecer su contraseña.\n"
            f"Use este enlace dentro de {RESET_TOKEN_MINUTES} minutos: {link}\n"
            "Si usted no lo pidió, ignore este mensaje."
        ),
        idempotency_key=f"password-reset:{token_hash[:16]}",
    )
    await session.commit()


async def reset_password(session: AsyncSession, token: str, new_password: str) -> User:
    """Aplica el restablecimiento: consume el token y revoca las sesiones abiertas."""
    now = utc_now()
    result = await session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_refresh_token(token)
        )
    )
    record = result.scalar_one_or_none()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise LoginDeniedError(400, "invalid_reset_token")

    user = await session.get(User, record.user_id)
    if user is None or user.status != STATUS_ACTIVO:
        raise LoginDeniedError(400, "invalid_reset_token")

    user.password_hash = hash_password(new_password)
    user.failed_logins = 0
    user.locked_until = None
    record.used_at = now

    refreshes = await session.execute(
        select(RefreshToken).where(RefreshToken.user_id == user.id)
    )
    for refresh in refreshes.scalars():
        if refresh.revoked_at is None:
            refresh.revoked_at = now
    await session.commit()
    return user


async def purge_expired_tokens(session: AsyncSession) -> int:
    """Elimina los tokens vencidos (limpieza de `daily`, `docs/06` AF-02).

    Borra `refresh_tokens` y `password_reset_tokens` ya vencidos; los vigentes
    no se tocan. Devuelve la cantidad de filas eliminadas.
    """
    now = utc_now()
    refreshes = (
        await session.execute(
            delete(RefreshToken)
            .where(RefreshToken.expires_at < now)
            .returning(RefreshToken.id)
        )
    ).scalars().all()
    resets = (
        await session.execute(
            delete(PasswordResetToken)
            .where(PasswordResetToken.expires_at < now)
            .returning(PasswordResetToken.id)
        )
    ).scalars().all()
    await session.commit()
    return len(refreshes) + len(resets)
