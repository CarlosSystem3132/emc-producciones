"""Fase 5 — observabilidad (`docs/09`; DEV-13 en `docs/14` §5).

Criterios que se comprueban aquí:

- `SENTRY_DSN` se lee desde el entorno (`docs/08` §5) y sin ella Sentry queda
  deshabilitado: la API no envía telemetría a servicios externos sin
  configuración explícita del propietario.
- Los logs de la aplicación y de las librerías se emiten en JSON
  (`docs/09`: structlog JSON).
"""

from __future__ import annotations

import json
import logging

import pytest
import sentry_sdk
import structlog

from app.core.config import Settings
from app.core.observability import configure_logging, init_sentry


def test_config_lee_sentry_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    """`SENTRY_DSN` entra en la configuración y por omisión está vacío (§5)."""
    monkeypatch.setenv("SENTRY_DSN", "https://clave@sentry.test/1")
    assert Settings.from_env().sentry_dsn == "https://clave@sentry.test/1"

    monkeypatch.delenv("SENTRY_DSN")
    assert Settings.from_env().sentry_dsn == ""


def test_sentry_solo_se_habilita_con_dsn() -> None:
    """Sin DSN no se inicializa cliente y la API no depende de servicios externos."""
    assert init_sentry("") is False
    assert sentry_sdk.get_client().is_active() is False


def test_logs_json_de_aplicacion_y_biblioteca(capsys: pytest.CaptureFixture[str]) -> None:
    """`configure_logging` deja aplicación y librerías con logs JSON (`docs/09`)."""
    configure_logging()
    structlog.get_logger("emc.test").info("evento_de_prueba", detalle=3)
    logging.getLogger("emc.test.stdlib").warning("aviso_de_prueba")

    lineas = [linea for linea in capsys.readouterr().err.splitlines() if linea.strip()]
    assert len(lineas) == 2
    evento = json.loads(lineas[0])
    aviso = json.loads(lineas[1])

    assert evento["event"] == "evento_de_prueba"
    assert evento["detalle"] == 3
    assert evento["level"] == "info"
    assert evento["timestamp"]

    assert aviso["event"] == "aviso_de_prueba"
    assert aviso["level"] == "warning"
    assert aviso["timestamp"]
