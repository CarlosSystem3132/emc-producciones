"""Configuración de la API.

Toda configuración proviene de variables de entorno (`docs/08` §5).
Los secretos nunca se escriben en código, logs ni prompts.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, cast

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


def _default_templates_dir() -> str:
    """`templates/layouts/expoinco` del repositorio (`docs/07` §2).

    En el contenedor se sobreescribe con `TEMPLATES_DIR` porque el código vive en
    `/srv/api` y los layouts se copian junto a él (`docs/08` §3).
    """
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.abspath(os.path.join(here, "..", "..", "templates", "layouts", "expoinco"))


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
    refresh_cookie_samesite: Literal["lax", "strict", "none"]

    timezone: str

    n8n_webhook_base_url: str
    n8n_webhook_secret: str
    turnstile_secret: str
    signing_secret: str
    templates_dir: str

    # Almacenamiento de archivos (R2/S3, `docs/08` §5). Vacío = sin configurar.
    s3_endpoint: str
    s3_bucket: str
    s3_key: str
    s3_secret: str

    # Observabilidad (`docs/09`): vacío = Sentry deshabilitado, sin envío externo.
    sentry_dsn: str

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
        cookie_samesite = os.environ.get("REFRESH_COOKIE_SAMESITE", "lax").strip().lower()
        if cookie_samesite not in {"lax", "strict", "none"}:
            raise RuntimeError("REFRESH_COOKIE_SAMESITE debe ser lax, strict o none")
        samesite = cast(Literal["lax", "strict", "none"], cookie_samesite)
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
            refresh_cookie_samesite=samesite,
            timezone=os.environ.get("TZ", "America/La_Paz"),
            n8n_webhook_base_url=os.environ.get("N8N_WEBHOOK_BASE_URL", "").rstrip("/"),
            n8n_webhook_secret=os.environ.get("N8N_WEBHOOK_SECRET", ""),
            turnstile_secret=os.environ.get("TURNSTILE_SECRET", ""),
            signing_secret=os.environ.get("SIGNING_SECRET", ""),
            templates_dir=os.environ.get("TEMPLATES_DIR", _default_templates_dir()),
            s3_endpoint=os.environ.get("S3_ENDPOINT", "").rstrip("/"),
            s3_bucket=os.environ.get("S3_BUCKET", ""),
            s3_key=os.environ.get("S3_KEY", ""),
            s3_secret=os.environ.get("S3_SECRET", ""),
            sentry_dsn=os.environ.get("SENTRY_DSN", ""),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
