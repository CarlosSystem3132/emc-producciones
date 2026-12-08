"""Herramientas del agente de chat (AF-06, `docs/06`).

Cinco herramientas documentadas: `buscar_faq`, `info_evento`,
`listar_stands_disponibles`, `ver_paquetes` y `abrir_formulario`. Las cuatro
primeras devuelven **solo información pública** (`docs/04` §7: el chat nunca
recibe datos de clientes) y se ejecutan en el backend **antes** de llamar al
modelo: la IA propone la respuesta y el backend decide qué datos existen
(`AGENTS.md` regla 3).

`abrir_formulario` no consulta datos: es la acción de interfaz que abre el
formulario corto (`docs/03` §1.2) y se expresa en el campo `accion_ui`.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.faq import service as faq_service
from app.modules.packages.models import Package
from app.modules.settings.models import Event
from app.modules.stands.models import Stand, Zone

#: Máximo de códigos de stand que se entregan al modelo (el plano completo está
#: en el sitio público y no cabe en un prompt).
MAX_STAND_CODES = 24

TOOL_SPECS: tuple[tuple[str, str], ...] = (
    ("buscar_faq", "Busca en las preguntas frecuentes aprobadas por EMC."),
    ("info_evento", "Datos públicos del evento: nombre, fechas y lugar."),
    (
        "listar_stands_disponibles",
        "Ocupación real del plano: stands disponibles, reservados y vendidos.",
    ),
    ("ver_paquetes", "Paquetes oficiales con precio y beneficios."),
    ("abrir_formulario", "Acción de interfaz: invitar al visitante a dejar sus datos."),
)


async def buscar_faq(db: AsyncSession, question: str) -> list[dict[str, Any]]:
    matches = await faq_service.search(db, question, limit=3)
    return [
        {"pregunta": match.question, "respuesta": match.answer}
        for match in matches
    ]


async def info_evento(db: AsyncSession) -> dict[str, Any]:
    event = (await db.execute(select(Event).order_by(Event.id).limit(1))).scalar_one_or_none()
    if event is None:
        return {"nombre": "", "fecha": None, "lugar": ""}
    return {
        "nombre": event.name,
        "fecha": event.event_date.isoformat() if isinstance(event.event_date, date) else None,
        "lugar": event.venue,
    }


async def listar_stands_disponibles(db: AsyncSession) -> dict[str, Any]:
    """Resumen del inventario público; sin datos de clientes ni temporizadores."""
    rows = (
        await db.execute(
            select(Stand, Zone.name)
            .join(Zone, Zone.id == Stand.zone_id)
            .where(Stand.enabled.is_(True))
            .order_by(Stand.id)
        )
    ).all()
    por_estado: dict[str, int] = {"disponible": 0, "reservado": 0, "vendido": 0}
    por_zona: dict[str, dict[str, int]] = {}
    disponibles: list[str] = []
    for stand, zone_name in rows:
        publico = public_status(stand)
        por_estado[publico] = por_estado.get(publico, 0) + 1
        zona = por_zona.setdefault(zone_name, {"disponible": 0, "reservado": 0, "vendido": 0})
        zona[publico] += 1
        if publico == "disponible" and len(disponibles) < MAX_STAND_CODES:
            disponibles.append(stand.code)
    return {
        "total": sum(por_estado.values()),
        "por_estado": por_estado,
        "por_zona": por_zona,
        "codigos_disponibles": disponibles,
    }


async def ver_paquetes(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Package).where(Package.active.is_(True)).order_by(Package.sort_order, Package.id)
        )
    ).scalars().all()
    return [
        {
            "nombre": row.name,
            "descripcion": row.description,
            "precio": _money(row.price),
            "moneda": row.currency,
            "beneficios": list(row.benefits or []),
            "aplica_a": row.applies_to,
        }
        for row in rows
    ]


def public_status(stand: Stand) -> str:
    """Estado público de 3 valores (`docs/03` §0): el bloqueo se publica Reservado."""
    if stand.status == "vendido":
        return "vendido"
    if stand.status in ("bloqueado_temporal", "reservado"):
        return "reservado"
    return "disponible"


def _money(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


async def approved_context(db: AsyncSession, question: str) -> dict[str, Any]:
    """Información aprobada que se entrega al modelo junto con las herramientas."""
    return {
        "preguntas_frecuentes": await buscar_faq(db, question),
        "evento": await info_evento(db),
        "stands": await listar_stands_disponibles(db),
        "paquetes": await ver_paquetes(db),
    }


def describe_tools() -> str:
    return "\n".join(f"- {name}: {description}" for name, description in TOOL_SPECS)
