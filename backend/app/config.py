"""Configuración de la API.

Toda configuración proviene de variables de entorno (`docs/08` §5).
Los secretos nunca se escriben en código, logs ni prompts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

_REQUIRED = ("DATABASE_URL", "JWT_SECRET", "INTERNAL_API_KEY")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Variable de entorno {name} debe ser entera, llegó: {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    """Configuración validada de la aplicación."""

    database_url: str
    jwt_secret: str
    internal_api_key: str

    jwt_access_minutes: int
    refresh_days: int

    allowed_origins: tuple[str, ...]
    public_site_url: str
    panel_url: str
    api_url: str

    refresh_cookie_name: str
    refresh_cookie_domain: str
    refresh_cookie_secure: bool

    timezone: str

    @classmethod
    def from_env(cls) -> Settings:
        missing = [name for name in _REQUIRED if not os.environ.get(name)]
        if missing:
            raise RuntimeError(
                "Faltan variables de entorno requeridas: " + ", ".join(sorted(missing))
            )
        origins = tuple(
            origin.strip()
            for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
            if origin.strip()
        )
        return cls(
            database_url=os.environ["DATABASE_URL"],
            jwt_secret=os.environ["JWT_SECRET"],
            internal_api_key=os.environ["INTERNAL_API_KEY"],
            jwt_access_minutes=_env_int("JWT_ACCESS_MINUTES", 15),
            refresh_days=_env_int("REFRESH_DAYS", 14),
            allowed_origins=origins,
            public_site_url=os.environ.get("PUBLIC_SITE_URL", ""),
            panel_url=os.environ.get("PANEL_URL", ""),
            api_url=os.environ.get("API_URL", ""),
            refresh_cookie_name=os.environ.get("REFRESH_COOKIE_NAME", "emc_refresh"),
            refresh_cookie_domain=os.environ.get("REFRESH_COOKIE_DOMAIN", ""),
            refresh_cookie_secure=_env_bool("REFRESH_COOKIE_SECURE", True),
            timezone=os.environ.get("TZ", "America/La_Paz"),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
