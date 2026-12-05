"""Documentos (`docs/04` §1.4) y su render PDF (`docs/06` AF-05, `docs/07`).

La constancia de una solicitud web se crea al registrar la solicitud y **el PDF se
genera bajo demanda** (`docs/06` AF-01 paso 9). El diseño es el EXPOINCO de
`templates/layouts/expoinco/`; no se rediseña sin aprobación (`AGENTS.md` regla 12).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.companies.models import Company, Contact
from app.modules.documents.models import Document
from app.modules.documents.pdf import render, MESES as pdf_MESES
from app.modules.leads.models import Lead
from app.modules.settings.service import get_setting
from app.modules.stands.models import Stand
from app.modules.users.models import ExecutiveProfile, User

KIND_CONSTANCIA = "constancia"
STATUS_GENERADO = "generado"
STATUS_ENVIADO = "enviado"
STATUS_ANULADO = "anulado"

LAYOUT_MEMBRETE = "membrete.html.j2"
SITE_URL = "https://www.expoinmobiliariayconstruccion.com"


def _now() -> datetime:
    return datetime.now(UTC)


def _fmt_money(value: Decimal | None, currency: str = "$us") -> str:
    if value is None:
        return f"{currency} 0.00"
    return f"{currency} {value:.2f}"


def _fecha_emision_larga() -> str:
    now = _now()
    return f"{now.day} de {pdf_MESES[now.month - 1]} de {now.year}"


def _saludo(contact: Contact | None, company: Company) -> str:
    if contact is not None and contact.full_name:
        return f"Estimado/a {contact.full_name}"
    return f"Estimados señores de {company.legal_name}"


async def next_code(db: AsyncSession, prefix: str = "C") -> str:
    """Código correlativo del documento (`documento.codigo`)."""
    last = (
        await db.execute(
            select(Document.code).where(Document.code.like(f"{prefix}-%")).order_by(Document.id.desc())
        )
    ).scalars().first()
    sequence = int(last.split("-")[-1]) + 1 if last else 1
    return f"{prefix}-{sequence:06d}"


async def create_constancia(
    db: AsyncSession,
    *,
    lead: Lead,
    company: Company,
    contact: Contact | None,
    stands: list[Stand],
    executive: User | None,
    hold_minutes: int,
) -> Document:
    """Crea la constancia de una solicitud web (`docs/06` AF-01 paso 9)."""
    code = await next_code(db, "C")
    document = Document(
        kind=KIND_CONSTANCIA,
        lead_id=lead.id,
        company_id=company.id,
        contact_id=contact.id if contact is not None else None,
        template_version_id=None,
        data_snapshot={
            "empresa": {"razon_social": company.legal_name},
            "contacto": {
                "nombre": contact.full_name if contact is not None else None,
                "cargo": contact.position if contact is not None else None,
                "saludo": _saludo(contact, company),
            },
            "ejecutivo": {"nombre": executive.full_name if executive is not None else None},
            "stands": [
                {"codigo": s.code, "zona": s.zone_id, "tipo": s.type, "area_m2": str(s.area_m2)}
                for s in stands
            ],
            "bloqueo": {"minutos": hold_minutes},
            "codigo": code,
        },
        status=STATUS_GENERADO,
        code=code,
        created_by_kind="sistema",
    )
    db.add(document)
    await db.flush()
    return document


async def _layout_context(db: AsyncSession, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Contexto del layout EXPOINCO (`docs/07` §5) a partir del snapshot."""
    profile = (
        await db.execute(select(ExecutiveProfile).order_by(ExecutiveProfile.user_id).limit(1))
    ).scalar_one_or_none()
    org = await get_setting(db, "org.profile") or {}
    legal = await get_setting(db, "org.legal_fields") or {}

    codes = ", ".join(s["codigo"] for s in snapshot.get("stands", []))
    minutes = int(snapshot.get("bloqueo", {}).get("minutos", 30))
    body = (
        "<p>De nuestra mayor consideración:</p>"
        f"<p>Por la presente confirmamos que hemos registrado su solicitud de reserva "
        f"del stand <strong>{codes}</strong>. El stand queda "
        f"<strong>bloqueado por {minutes} minutos</strong>; este documento "
        f"<strong>no constituye una venta</strong> y la reserva se confirma con el "
        f"ejecutivo asignado.</p>"
        "<p>Sin otro particular, le saludamos atentamente.</p>"
    )
    return {
        "titulo": "EXPOINCO - Constancia de solicitud de reserva",
        "marca": {},
        "moneda": org.get("currency", "$us"),
        "evento": {
            "fecha_larga": "del 21 al 23 de abril de 2027",
            "anio": "2027",
            "lugar": "Polideportivo Héroes de Octubre\nEl Alto – La Paz, Bolivia",
        },
        "remitente": {
            "razon_social": org.get("legal_name", "EMC Producciones"),
            "area": "Dirección Comercial",
            "ciudad": org.get("city", "Santa Cruz de la Sierra"),
            "correo": org.get("email", "contacto@expoinmobiliariayconstruccion.com"),
            "whatsapp": org.get("whatsapp", ""),
            "whatsapp_url": "",
            "telefono_fijo": org.get("phone", ""),
            "telefono_fijo_tel": "",
            "direccion": org.get("address", ""),
            "mapa_url": "",
        },
        "sitio": {"url": SITE_URL},
        "empresa": snapshot.get("empresa", {}),
        "contacto": snapshot.get("contacto", {}),
        "ejecutivo": snapshot.get("ejecutivo", {}),
        "documento": {
            "codigo": snapshot.get("codigo", ""),
            "fecha_emision_larga": _fecha_emision_larga(),
        },
        "asunto": "Constancia de solicitud de reserva de stands — EXPOINCO Internacional 2027",
        "condiciones": {
            "vigencia": (await get_setting(db, "pricing.proposal_validity")) or "",
            "pago": (await get_setting(db, "pricing.payment_terms")) or "",
        },
        "stand": {"precio_m2_fmt": _fmt_money(Decimal(str(legal.get("price_per_m2", 0))))},
        "cuerpo_html": body,
    }


async def render_pdf(db: AsyncSession, document_id: int) -> bytes:
    """Genera el PDF del documento. Si no cabe en una hoja, `document_overflow`."""
    document = await db.get(Document, document_id)
    if document is None:
        raise ProblemError(404, "not_found", entity="document")
    if document.status == STATUS_ANULADO:
        raise ProblemError(409, "conflict", reason="document_void")

    context = await _layout_context(db, document.data_snapshot or {})
    try:
        return render(LAYOUT_MEMBRETE, context, "letter")
    except Exception as exc:  # noqa: BLE001  (se traduce a un error de dominio estable)
        raise ProblemError(422, "document_overflow") from exc
