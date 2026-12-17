"""Errores de la API en formato `application/problem+json` (`docs/04` §6).

Cada error tiene un `code` estable que la interfaz traduce (`AGENTS.md` regla 11).
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

CONTENT_TYPE = "application/problem+json"

_TITLES: dict[str, str] = {
    "invalid_credentials": "Credenciales inválidas",
    "invalid_token": "Token inválido",
    "invalid_refresh_token": "Token de refresco inválido",
    "missing_token": "Falta token de acceso",
    "missing_refresh_token": "Falta token de refresco",
    "account_locked": "Cuenta bloqueada temporalmente",
    "account_blocked": "Cuenta bloqueada",
    "account_inactive": "Cuenta inactiva",
    "forbidden_role": "Rol insuficiente",
    "invalid_internal_key": "Clave interna inválida",
    "not_found": "No encontrado",
    "conflict": "Conflicto de estado",
    "validation_error": "Datos inválidos",
    "database_unavailable": "Base de datos no disponible",
    "password_too_short": "Contraseña demasiado corta",
    "password_too_long": "Contraseña demasiado larga",
    "discount_over_cap": "Descuento sobre el tope",
    "invalid_transition": "Transición de estado inválida",
    "invalid_stage": "Cambio de etapa inválido",
    "no_candidates": "Sin ejecutivos disponibles",
    "already_processed": "Ya procesado",
    "has_active_reservation": "Tiene reserva activa",
    "stand_not_available": "Stand no disponible",
    "company_has_sales": "Paquete con ventas",
    "unknown_key": "Clave desconocida",
    "configuration_missing": "Configuración requerida",
    "suppressed": "Destino en lista de exclusión",
}


class ProblemError(Exception):
    """Error de dominio que se traduce a problem+json."""

    def __init__(self, status_code: int, code: str, **extra: Any) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.extra = extra


def problem_body(status_code: int, code: str, **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": f"urn:emc:error:{code}",
        "title": _TITLES.get(code, "Error"),
        "status": status_code,
        "detail": code,
    }
    body.update(extra)
    return body


def problem_response(status_code: int, code: str, **extra: Any) -> JSONResponse:
    # `jsonable_encoder` hace serializable todo el cuerpo (p. ej. `Decimal` en los
    # `ctx` de los errores de validación de Pydantic, `docs/04` §6).
    content = jsonable_encoder(problem_body(status_code, code, **extra))
    return JSONResponse(
        status_code=status_code, content=content, media_type=CONTENT_TYPE
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, ProblemError):
        return problem_response(exc.status_code, exc.code, **exc.extra)
    if isinstance(exc, (HTTPException, StarletteHTTPException)):
        code = exc.detail if isinstance(exc.detail, str) else "conflict"
        return problem_response(exc.status_code, code)
    if isinstance(exc, RequestValidationError):
        return problem_response(422, "validation_error", errors=exc.errors())
    raise exc
