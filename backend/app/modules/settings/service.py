"""Ajustes de la organización (`docs/04` §1.1). Claves y valores por defecto documentados."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.settings.models import OrganizationSettings

# Claves válidas con su valor por defecto (`docs/04` §1.1).
SETTING_KEYS: dict[str, Any] = {
    "org.profile": {},
    "org.legal_fields": {},
    "hold.minutes": 30,
    "hold.warning_minutes": 10,
    "hold.max_stands": 3,
    # Duración comercial de la negociación: **no** hay valor productivo supuesto.
    # El administrador debe configurarla antes de producción (`docs/12` DEC-01).
    "negotiation.minutes": None,
    "negotiation.warning_minutes": 10,
    "alerts.new_lead_hours": 4,
    "alerts.inactive_days": 7,
    "business.hours": {},
    "business.timezone": "America/La_Paz",
    "automation.window": {"days": "lun-sab", "from": "08:00", "to": "20:00"},
    "discount.exec_max_pct": 0,
    "pricing.currency": "$us",
    "pricing.base_per_m2": None,
    "pricing.payment_terms": None,
    "pricing.proposal_validity": None,
    "stand.basic_benefits": [],
    "legal.texts": {},
    "invitations.mode": "manual",
    "invitations.wait_hours": 24,
    "invitations.sending": {
        "batch": [8, 12], "interval_minutes": [20, 40], "window": "08:30-18:00",
    },
    "document.page": "letter",
    # «Tema y marca» de plantillas (`docs/03` §3.6): textos de encabezado y pie y
    # colores de marca. Tipografías y logo viven en el layout del repositorio.
    "templates.theme": {
        "marca_nombre": "",
        "marca_subtitulo": "",
        "firma_pie": "",
        "color_dorado": "#F5B301",
        "color_oscuro": "#3A3A3A",
        "logo_key": "",
    },
    "chat.config": {
        "limites": {"max_caracteres": 500, "mensajes_por_ip": 20, "ventana_minutos": 10},
        "mensaje_sin_ia": (
            "En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará"
        ),
    },
}


def validate_key(key: str) -> None:
    if key not in SETTING_KEYS:
        raise ProblemError(404, "unknown_key", key=key)


async def get_setting(db: AsyncSession, key: str) -> Any:
    validate_key(key)
    row = await db.get(OrganizationSettings, key)
    return row.value if row is not None else SETTING_KEYS[key]


async def put_setting(db: AsyncSession, key: str, value: Any, updated_by: int | None) -> Any:
    validate_key(key)
    row = await db.get(OrganizationSettings, key)
    if row is None:
        row = OrganizationSettings(key=key, value=value, updated_by=updated_by)
        db.add(row)
    else:
        row.value = value
        row.updated_by = updated_by
    await db.commit()
    return value


async def get_numeric_setting(db: AsyncSession, key: str, default: float | int) -> float | int:
    value = await get_setting(db, key)
    if isinstance(value, (int, float)):
        return value
    return default
