"""Reloj único del backend: el instante actual en UTC.

Todos los módulos que necesitan «ahora» usan `utc_now`; no se reimplementa
`datetime.now(UTC)` en cada módulo (`AGENTS.md`: funciones reutilizables
centralizadas).
"""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Instante actual con zona horaria UTC."""
    return datetime.now(UTC)
