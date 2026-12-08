"""Seguridad: Argon2id, JWT de acceso y tokens de refresco (`docs/04` §8).

- Contraseñas con Argon2id.
- Acceso de 15 minutos (configurable) firmado con HS256.
- Refresco rotativo: solo se guarda el hash SHA-256 del token.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.clock import utc_now
from app.core.config import get_settings

_password_hasher = PasswordHasher()

ACCESS_TOKEN_TYPE = "access"
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


class AuthError(Exception):
    """Credencial o token inválido."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def check_password_policy(password: str) -> str | None:
    """Devuelve el código de error si la contraseña no cumple la política mínima."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return "password_too_short"
    if len(password) > MAX_PASSWORD_LENGTH:
        return "password_too_long"
    return None


def create_access_token(user_id: int, role: str) -> str:
    settings = get_settings()
    now = utc_now()
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "role", "type", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise AuthError("invalid_token") from exc
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise AuthError("invalid_token")
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """Devuelve (token crudo, hash SHA-256 para persistir)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw_token: str) -> str:
    return hmac.new(
        get_settings().jwt_secret.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
