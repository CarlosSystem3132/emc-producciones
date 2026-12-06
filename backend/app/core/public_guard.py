"""Protección de los POST públicos (`docs/04` §6.1 y §8): Turnstile, honeypot
y límite de tasa por IP y correo.

- Turnstile: si `TURNSTILE_SECRET` está vacío (entorno local) no se exige el
  token; en producción la variable debe estar definida.
- Honeypot: el campo oculto `web` debe llegar vacío.
- Límite de tasa: memoria del proceso (la API corre en una sola instancia;
  no hay workers, `AGENTS.md` regla 4). 5 intentos por ventana de 10 minutos
  por IP y por correo.
"""

from __future__ import annotations

import time
from collections import deque

import httpx

from app.core.config import get_settings
from app.core.errors import ProblemError

TURNSTILE_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
RATE_LIMIT_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 600


class _SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._hits.setdefault(key, deque())
        while bucket and bucket[0] <= now - RATE_LIMIT_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_ATTEMPTS:
            return False
        bucket.append(now)
        return True


_window = _SlidingWindow()


def check_honeypot(value: str | None) -> None:
    if value:
        # Bots que rellenan el campo oculto: se rechaza sin revelar el motivo.
        raise ProblemError(422, "validation_error", reason="invalid_request")


def check_rate_limit(*, ip: str | None, email: str | None) -> None:
    keys = [f"ip:{ip}"] if ip else []
    if email:
        keys.append(f"correo:{email.lower()}")
    for key in keys:
        if not _window.allow(key):
            raise ProblemError(429, "rate_limited")


async def verify_turnstile(token: str | None, ip: str | None) -> None:
    """Valida el token de Cloudflare Turnstile; 403 si no pasa."""
    secret = get_settings().turnstile_secret
    if not secret:
        return  # entorno local sin Turnstile configurado
    if not token:
        raise ProblemError(403, "turnstile_required")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                TURNSTILE_URL,
                data={"secret": secret, "response": token, "remoteip": ip or ""},
            )
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProblemError(403, "turnstile_failed") from exc
    if not payload.get("success"):
        raise ProblemError(403, "turnstile_failed")
