"""Observabilidad de la API: logs JSON (`structlog`) y errores con Sentry (`docs/09`).

La captura de errores se habilita únicamente cuando existe la variable de entorno
`SENTRY_DSN` (`docs/08` §5); sin ella la API no envía telemetría a ningún servicio
externo. El DSN nunca se escribe en código ni se registra en los logs
(`AGENTS.md` regla 10) y los eventos se envían con la recolección de datos
reducida al mínimo: sin datos personales, cabeceras, cookies ni cuerpos de
petición (ver `init_sentry`).

Los logs se emiten en JSON, una línea por evento, con nivel, marca de tiempo y
contexto; es el formato que consumen Render, Northflank y Sentry (`docs/09`).
Los registros de las librerías (Uvicorn, SQLAlchemy) pasan por el mismo
formateador que los de la aplicación.
"""

from __future__ import annotations

import logging

import sentry_sdk
import structlog
from structlog.typing import Processor

#: Procesadores comunes a los registros propios y a los de las librerías.
_SHARED_PROCESSORS: list[Processor] = [
    structlog.contextvars.merge_contextvars,
    structlog.stdlib.add_log_level,
    structlog.stdlib.PositionalArgumentsFormatter(),
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.StackInfoRenderer(),
    structlog.processors.format_exc_info,
]


def configure_logging() -> None:
    """Logs de la aplicación y de las librerías en JSON (`docs/09`: structlog JSON)."""
    handler = logging.StreamHandler()
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=_SHARED_PROCESSORS,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    structlog.configure(
        processors=[*_SHARED_PROCESSORS, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def init_sentry(dsn: str) -> bool:
    """Habilita Sentry solo con `SENTRY_DSN` configurado (`docs/09`, `docs/08` §5).

    Devuelve `True` si la captura quedó activa. Sin DSN no se inicializa ningún
    cliente: la API no depende de servicios externos para operar.
    """
    if not dsn:
        return False
    # Recolección reducida al mínimo: sin datos personales, cabeceras, cookies,
    # cuerpos de petición ni variables de las pilas (`AGENTS.md`, seguridad).
    sentry_sdk.init(
        dsn=dsn,
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "off"}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
    )
    return True
