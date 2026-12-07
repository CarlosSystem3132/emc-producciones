"""Contexto de datos de las plantillas (`docs/07` §5): lo arma ya formateado el backend.

Compartido por documentos (`docs/06` AF-05), invitaciones (AF-04) y las vistas
previas de plantillas. Los datos de negocio (precios, textos legales, datos de la
organización) salen de Configuración (`AGENTS.md` regla 1); los valores por defecto
son los documentados en `docs/03` §5 y `docs/07` §8.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Contact, Rubro
from app.modules.documents.pdf import MESES
from app.modules.settings import service as settings_service
from app.modules.settings.models import Event
from app.modules.users.models import User

EVENT_NAME_DEFAULT = "Expo Inmobiliaria y Construcción EMC El Alto 2027"
EVENT_DATE_DEFAULT = "21, 22 y 23 de abril de 2027"
EVENT_DATE_LONG_DEFAULT = "del 21 al 23 de abril de 2027"
EVENT_YEAR_DEFAULT = "2027"
EVENT_VENUE_DEFAULT = "Polideportivo Héroes de Octubre\nEl Alto - La Paz, Bolivia"
SITE_URL_DEFAULT = "https://www.expoinmobiliariayconstruccion.com"
LEGAL_NAME_DEFAULT = "EMC Producciones"
SENDER_AREA = "Dirección Comercial"


def now() -> datetime:
    return datetime.now(UTC)


def fmt_money(value: Decimal | None, currency: str = "$us") -> str:
    if value is None:
        return f"{currency} 0.00"
    return f"{currency} {value:.2f}"


def fecha_emision_larga(issued_at: datetime | None = None) -> str:
    moment = issued_at or now()
    return f"{moment.day} de {MESES[moment.month - 1]} de {moment.year}"


def saludo(contact: Contact | None, company: Company) -> str:
    """`contacto.saludo`: «Estimado/a {nombre}» o, sin nombre, «Estimados señores de {empresa}»."""
    if contact is not None and contact.full_name:
        return f"Estimado/a {contact.full_name}"
    return f"Estimados señores de {company.legal_name}"


async def event_context(db: AsyncSession) -> dict[str, Any]:
    """`evento.*` desde la fila de `events` (Configuración · Evento)."""
    event = (
        await db.execute(select(Event).order_by(Event.id).limit(1))
    ).scalar_one_or_none()
    name = (event.name if event else None) or EVENT_NAME_DEFAULT
    date_text = (event.event_date if event else None) or EVENT_DATE_DEFAULT
    venue = (event.venue if event else None) or EVENT_VENUE_DEFAULT
    return {
        "nombre": name,
        "fecha": date_text,
        "fecha_larga": EVENT_DATE_LONG_DEFAULT,
        "anio": EVENT_YEAR_DEFAULT,
        "lugar": venue,
    }


async def organization_context(db: AsyncSession) -> dict[str, Any]:
    """`remitente.*`, `sitio.*`, `condiciones.*` y `moneda` desde Configuración."""
    org = (await settings_service.get_setting(db, "org.profile")) or {}
    legal = (await settings_service.get_setting(db, "org.legal_fields")) or {}
    legal_lines = [
        f"{item.get('campo')}: {item.get('valor')}"
        for item in legal.values()
        if isinstance(item, dict) and item.get("campo") and item.get("valor")
    ] if isinstance(legal, dict) else []
    if not legal_lines and isinstance(legal, dict):
        legal_lines = [f"{key}: {value}" for key, value in legal.items() if isinstance(value, str)]
    currency = str((await settings_service.get_setting(db, "pricing.currency")) or "$us")
    remitente = {
        "razon_social": org.get("legal_name") or LEGAL_NAME_DEFAULT,
        "nit": org.get("nit") or "",
        "datos_legales": "\n".join(legal_lines),
        "correo": org.get("email") or "",
        "direccion": org.get("address") or "",
        "contacto": org.get("contact") or "",
        "area": SENDER_AREA,
        "ciudad": org.get("city") or "",
        "whatsapp": org.get("whatsapp") or "",
        "whatsapp_url": _wa_url(org.get("whatsapp")),
        "telefono_fijo": org.get("phone") or "",
        "telefono_fijo_tel": _tel_url(org.get("phone")),
        "mapa_url": _map_url(org.get("address")),
    }
    return {
        "moneda": currency,
        "remitente": remitente,
        "sitio": {"url": org.get("website") or SITE_URL_DEFAULT},
        "condiciones": {
            "vigencia": (await settings_service.get_setting(db, "pricing.proposal_validity")) or "",
            "pago": (await settings_service.get_setting(db, "pricing.payment_terms")) or "",
        },
    }


async def document_context(
    db: AsyncSession,
    *,
    code: str,
    issued_at: datetime | None = None,
    validez_hasta: str = "",
) -> dict[str, Any]:
    """`documento.*` (código y fechas de emisión)."""
    moment = issued_at or now()
    return {
        "documento": {
            "codigo": code,
            "fecha_emision": moment.strftime("%d/%m/%Y"),
            "fecha_emision_larga": fecha_emision_larga(moment),
            "validez_hasta": validez_hasta,
        }
    }


def company_context(
    company: Company, contact: Contact | None, *, rubro_name: str | None = None
) -> dict[str, Any]:
    """`empresa.*` y `contacto.*`; el saludo sigue la regla de `docs/07` §5."""
    return {
        "empresa": {
            "razon_social": company.legal_name,
            "nit": company.tax_id or "",
            "rubro": rubro_name or "",
            "ciudad": company.city or "",
            "pais": company.country,
        },
        "contacto": {
            "nombre": contact.full_name if contact else None,
            "cargo": contact.position if contact else None,
            "saludo": saludo(contact, company),
            "correo": (contact.email if contact else None) or "",
            "whatsapp": (contact.whatsapp_e164 if contact else None) or "",
        },
    }


def executive_context(user: User | None, profile: Any = None) -> dict[str, Any]:
    """`ejecutivo.*` (nombre, cargo, WhatsApp y correo público)."""
    return {
        "ejecutivo": {
            "nombre": getattr(user, "full_name", None) or "",
            "cargo": getattr(profile, "job_title", None) or "",
            "whatsapp": getattr(profile, "whatsapp_e164", None) or "",
            "correo": getattr(profile, "public_email", None) or getattr(user, "email", None) or "",
        }
    }


def example_company_context() -> dict[str, Any]:
    """Empresa y contacto de ejemplo para las vistas previas (`docs/03` §3.6)."""
    return {
        "empresa": {
            "razon_social": "Constructora Horizonte S.R.L.",
            "nit": "1234567890",
            "rubro": "Construcción",
            "ciudad": "Santa Cruz de la Sierra",
            "pais": "Bolivia",
        },
        "contacto": {
            "nombre": "María Quispe",
            "cargo": "Gerente Comercial",
            "saludo": "Estimado/a María Quispe",
            "correo": "maria.quispe@ejemplo.com",
            "whatsapp": "+59170000000",
        },
    }


def example_executive_context() -> dict[str, Any]:
    """Ejecutivo de ejemplo para las vistas previas."""
    return {
        "ejecutivo": {
            "nombre": "Juan Pérez",
            "cargo": "Ejecutivo de cuentas",
            "whatsapp": "+59170000001",
            "correo": "juan.perez@ejemplo.com",
        },
        "documento": {
            "codigo": "X-000000",
            "fecha_emision": "01/01/2027",
            "fecha_emision_larga": "1 de enero de 2027",
            "validez_hasta": "",
        },
    }


async def rubro_name(db: AsyncSession, rubro_id: int | None) -> str | None:
    if rubro_id is None:
        return None
    rubro = await db.get(Rubro, rubro_id)
    return rubro.name if rubro is not None else None


def _wa_url(value: Any) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return f"https://wa.me/{digits}" if digits else ""


def _tel_url(value: Any) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit() or ch == "+")


def _map_url(address: Any) -> str:
    text = str(address or "").strip()
    if not text:
        return ""
    return "https://www.google.com/maps/search/?api=1&query=" + text.replace(" ", "+")
