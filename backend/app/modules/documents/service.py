"""Documentos (`docs/04` §1.4) y su render PDF (`docs/06` AF-05, `docs/07`).

Dos caminos de creación:

- **Constancia** de una solicitud web (`docs/06` AF-01 paso 9): la crea el sistema
  y el PDF se genera bajo demanda.
- **Asistente «Nuevo documento»** (`docs/06` AF-05): documento desde una plantilla
  **publicada** (publicar = aprobar, `AGENTS.md` regla 8), con bloques editados,
  líneas de stands y precio. Sin IA y sin aprobación por documento.

El diseño es el EXPOINCO de `templates/layouts/expoinco/`; no se rediseña sin
aprobación (`AGENTS.md` regla 12). El PDF se genera **bajo demanda** (no hay R2 en
el entorno local); el `data_snapshot` conserva los datos usados (`docs/03` §3.7).
"""

from __future__ import annotations

import html
import io
import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.companies.models import Company, Contact
from app.modules.documents import context as doc_context
from app.modules.documents import templating
from app.modules.documents.models import Document
from app.modules.documents.pdf import DocumentOverflowError
from app.modules.documents.pdf import render as render_layout
from app.modules.leads.models import Lead
from app.modules.packages.models import Package
from app.modules.pricing import service as pricing
from app.modules.settings import service as settings_service
from app.modules.stands.models import Stand, Zone
from app.modules.templates.models import Template, TemplateVersion
from app.modules.users.models import ExecutiveProfile, User

KIND_CONSTANCIA = "constancia"
KIND_PROPUESTA = "propuesta"
KIND_CONTRATO = "contrato"
KIND_INVITACION_COMERCIAL = "invitacion_comercial"
KIND_INVITACION = "invitacion"
INVITATION_KINDS = frozenset({KIND_INVITACION, KIND_INVITACION_COMERCIAL})

STATUS_GENERADO = "generado"
STATUS_ENVIADO = "enviado"
STATUS_ANULADO = "anulado"

LAYOUT_MEMBRETE = "membrete.html.j2"
LAYOUT_INVITACION = "invitacion.html.j2"
PAGE_LETTER = "letter"

#: Códigos correlativos por tipo (`documento.codigo`).
CODE_PREFIXES = {
    KIND_CONSTANCIA: "C",
    KIND_PROPUESTA: "P",
    KIND_CONTRATO: "CT",
    KIND_INVITACION_COMERCIAL: "IC",
    "invitacion": "I",
    "nutricion": "N",
}

#: Encabezados documentados por tipo (`docs/03` §5) para `asunto` del layout.
KIND_LABELS = {
    KIND_CONSTANCIA: "Constancia de solicitud de reserva",
    KIND_PROPUESTA: "Propuesta de participación",
    KIND_CONTRATO: "Contrato de participación como expositor",
    KIND_INVITACION_COMERCIAL: "Invitación comercial",
    "invitacion": "Invitación",
    "nutricion": "Seguimiento",
}

#: Bloques editables de la invitación comercial (`docs/03` §5.7).
INVITACION_SECTION_IDS = (
    "titulo_antes", "titulo_despues", "intro", "seccion_paquetes", "seccion_valor",
    "valor_1_titulo", "valor_1_texto", "valor_2_titulo", "valor_2_texto",
    "valor_3_titulo", "valor_3_texto", "cta_titulo", "cta_texto",
)

INVITACION_DEFAULTS = {
    "titulo_antes": ("texto_formato", "Posicione a"),
    "titulo_despues": ("texto_formato", "en la Expo Inmobiliaria y Construcción EMC El Alto 2027"),
    "intro": (
        "texto_formato",
        "<strong>EMC Producciones</strong> organiza la Expo Inmobiliaria y Construcción EMC "
        "El Alto 2027, los días 21, 22 y 23 de abril de 2027 en El Alto, La Paz, Bolivia. "
        "La Expo reúne empresas de los sectores inmobiliario, construcción y maquinaria pesada.",
    ),
    "seccion_paquetes": ("texto_formato", "Paquetes de posicionamiento y auspicio"),
    "seccion_valor": ("texto_formato", "Información para expositores"),
    "valor_1_titulo": ("texto_formato", "Beneficios básicos del stand"),
    "valor_1_texto": (
        "texto_formato",
        "Cada stand tiene 9 m². Incluye estructura modular, paneles, cenefa con el nombre "
        "de la empresa, iluminación LED, toma eléctrica, acreditaciones e inclusión en el directorio web.",
    ),
    "valor_2_titulo": ("texto_formato", "Paquetes oficiales"),
    "valor_2_texto": (
        "texto_formato",
        "Elige entre Oro, Platino o Diamante. Cada paquete se aplica a un stand individual "
        "de 9 m² y su precio reemplaza al precio base del stand.",
    ),
    "valor_3_titulo": ("texto_formato", "Disponibilidad actualizada"),
    "valor_3_texto": (
        "texto_formato",
        "Consulta el plano actualizado para ver los stands disponibles y selecciona la opción "
        "que deseas incluir en tu solicitud.",
    ),
    "cta_titulo": ("texto_formato", "Solicita información sobre un stand"),
    "cta_texto": (
        "texto_formato",
        "Selecciona un stand disponible en el plano y completa el formulario. Un ejecutivo "
        "se comunicará contigo para continuar la atención.",
    ),
}

INVITACION_DEFAULT_BLOCKS = [
    {"id": block_id, "tipo": block_type, "contenido": content, "locked": False}
    for block_id in INVITACION_SECTION_IDS
    for block_type, content in (INVITACION_DEFAULTS[block_id],)
]


def _fmt_money(value: Decimal | None, currency: str = "$us") -> str:
    return doc_context.fmt_money(value, currency)


def _snapshot_money(value: Any, currency: Any) -> str:
    """Importe guardado en el snapshot en formato legible; tolera vacíos."""
    try:
        amount = Decimal(str(value if value not in (None, "") else 0))
    except Exception:
        amount = Decimal(0)
    return _fmt_money(amount, str(currency or "$us"))


def _fmt_moment(value: str) -> str:
    """Marca ISO del snapshot como fecha y hora del documento (`docs/03` §5.2.3)."""
    try:
        return datetime.fromisoformat(value).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return ""


def _saludo(contact: Contact | None, company: Company) -> str:
    return doc_context.saludo(contact, company)


async def next_code(db: AsyncSession, prefix: str = "C") -> str:
    """Código correlativo del documento (`documento.codigo`)."""
    last = (
        await db.execute(
            select(Document.code).where(Document.code.like(f"{prefix}-%")).order_by(Document.id.desc())
        )
    ).scalars().first()
    sequence = int(last.split("-")[-1]) + 1 if last else 1
    return f"{prefix}-{sequence:06d}"


# ----------------------------------------------------------------- constancia (AF-01)


async def create_constancia(
    db: AsyncSession,
    *,
    lead: Lead,
    company: Company,
    contact: Contact | None,
    stands: list[tuple[Stand, Package | None]],
    executive: User | None,
    executive_profile: Any | None = None,
    hold_minutes: int,
) -> Document:
    """Crea la constancia de una solicitud web (`docs/06` AF-01 paso 9).

    `stands` lleva el paquete elegido por stand (opcional): el paquete incluye el
    stand y reemplaza su precio (`docs/04` §1.8), de modo que el valor referencial
    de cada línea es el del paquete o el del stand. Los datos del ejecutivo se
    guardan completos porque la constancia los muestra (`docs/03` §5.2.4).
    """
    code = await next_code(db, CODE_PREFIXES[KIND_CONSTANCIA])
    legal = (await settings_service.get_setting(db, "legal.texts")) or {}
    zone_names = {
        zone.id: zone.name for zone in (await db.execute(select(Zone))).scalars()
    }
    hold_until = max(
        (stand.hold_expires_at for stand, _package in stands if stand.hold_expires_at),
        default=None,
    )
    executive_data = doc_context.executive_context(executive, executive_profile)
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
                "correo": (contact.email if contact is not None else None) or "",
                "whatsapp": (contact.whatsapp_e164 if contact is not None else None) or "",
            },
            # `docs/03` §5.2.4: nombre, cargo, WhatsApp y correo del ejecutivo.
            "ejecutivo": executive_data["ejecutivo"],
            "stands": [
                {
                    "codigo": stand.code,
                    "zona": zone_names.get(stand.zone_id, ""),
                    "tipo": stand.type,
                    "area_m2": str(stand.area_m2),
                    "paquete": (
                        package.name if package is not None else "Stand con paquete básico"
                    ),
                    "valor": str(
                        package.price
                        if package is not None
                        else stand.area_m2 * stand.price_per_m2
                    ),
                    "moneda": package.currency if package is not None else stand.currency,
                }
                for stand, package in stands
            ],
            "bloqueo": {
                "minutos": hold_minutes,
                "hasta": hold_until.isoformat() if hold_until else "",
            },
            "codigo": code,
            # Leyenda legal aprobada por el administrador (`docs/03` §3.12).
            "leyenda": str(legal.get("leyenda_constancia") or "").strip(),
        },
        status=STATUS_GENERADO,
        code=code,
        created_by_kind="sistema",
        created_at=utc_now(),
    )
    db.add(document)
    await db.flush()
    return document


def _constancia_body(snapshot: dict[str, Any]) -> str:
    """Cuerpo de la constancia con los puntos 1 a 4 de `docs/03` §5.2.

    La tabla de stands es «código | zona | tipo | área m² | paquete | valor
    referencial»; el valor es el del paquete o el del stand (`docs/04` §1.8).
    """
    empresa = snapshot.get("empresa", {}) or {}
    contacto = snapshot.get("contacto", {}) or {}
    ejecutivo = snapshot.get("ejecutivo", {}) or {}
    bloqueo = snapshot.get("bloqueo", {}) or {}
    stands = snapshot.get("stands", []) or []
    minutes = int(bloqueo.get("minutos", 30))
    hasta = _fmt_moment(str(bloqueo.get("hasta") or ""))
    leyenda = str(snapshot.get("leyenda") or "").strip()

    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('codigo') or ''))}</td>"
        f"<td>{html.escape(str(item.get('zona') or ''))}</td>"
        f"<td>{html.escape(str(item.get('tipo') or ''))}</td>"
        f"<td>{html.escape(str(item.get('area_m2') or ''))} m²</td>"
        f"<td>{html.escape(str(item.get('paquete') or ''))}</td>"
        f"<td>{html.escape(_snapshot_money(item.get('valor'), item.get('moneda')))}</td>"
        "</tr>"
        for item in stands
    )
    lines = [
        "<p>De nuestra mayor consideración:</p>",
        (
            "<p><strong>1. Empresa:</strong> "
            f"{html.escape(str(empresa.get('razon_social') or ''))} · "
            f"Correo: {html.escape(str(contacto.get('correo') or '—'))} · "
            f"WhatsApp: {html.escape(str(contacto.get('whatsapp') or '—'))}</p>"
        ),
        "<p><strong>2. Stand(s):</strong></p>"
        '<table class="c-table"><thead><tr>'
        "<th>Código</th><th>Zona</th><th>Tipo</th><th>Área</th><th>Paquete</th>"
        "<th>Valor referencial</th>"
        "</tr></thead>"
        f"<tbody>{rows}</tbody></table>",
        (
            f"<p><strong>3. Validez del bloqueo:</strong> {minutes} minutos"
            f"{', hasta ' + html.escape(hasta) if hasta else ''}.</p>"
        ),
        (
            "<p><strong>4. Ejecutivo asignado:</strong> "
            f"{html.escape(str(ejecutivo.get('nombre') or 'Por asignar'))} · "
            f"{html.escape(str(ejecutivo.get('cargo') or '—'))} · "
            f"{html.escape(str(ejecutivo.get('whatsapp') or '—'))} · "
            f"{html.escape(str(ejecutivo.get('correo') or '—'))}</p>"
        ),
        (
            "<p>Esta solicitud está sujeta a validación y confirmación por parte del "
            "ejecutivo asignado; <strong>no constituye una venta confirmada</strong>.</p>"
        ),
    ]
    if leyenda:
        lines.append(f"<p>{html.escape(leyenda)}</p>")
    lines.append("<p>Sin otro particular, le saludamos atentamente.</p>")
    return "".join(lines)


async def _constancia_context(db: AsyncSession, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Contexto del layout EXPOINCO (`docs/07` §5) de la constancia automática."""
    organization = await doc_context.organization_context(db)
    event = await doc_context.event_context(db)
    base_per_m2 = await settings_service.get_numeric_setting(db, "pricing.base_per_m2", 0)
    marca, tema_css = await _marca_context(db)
    return {
        "titulo": f"EXPOINCO - {KIND_LABELS[KIND_CONSTANCIA]}",
        "marca": marca,
        "tema_css": tema_css,
        **organization,
        "evento": event,
        "empresa": snapshot.get("empresa", {}),
        "contacto": snapshot.get("contacto", {}),
        "ejecutivo": snapshot.get("ejecutivo", {}),
        "documento": {
            "codigo": snapshot.get("codigo", ""),
            "fecha_emision_larga": doc_context.fecha_emision_larga(),
            "fecha_emision": utc_now().strftime("%d/%m/%Y"),
            "validez_hasta": _fmt_moment(
                str((snapshot.get("bloqueo", {}) or {}).get("hasta") or "")
            ),
        },
        "asunto": f"{KIND_LABELS[KIND_CONSTANCIA]} de stands — {event['nombre']}",
        "stand": {"precio_m2_fmt": _fmt_money(Decimal(str(base_per_m2)))},
        "paquetes": [],
        "bloques": {},
        "cuerpo_html": _constancia_body(snapshot),
    }


# ----------------------------------------------------------------- asistente (AF-05)


def _layout_for(kind: str) -> str:
    return LAYOUT_INVITACION if kind in INVITATION_KINDS else LAYOUT_MEMBRETE


#: Valores por defecto del tema (`docs/03` §3.6): dorado y oscuro de marca.
THEME_GOLD_DEFAULT = "#F5B301"
THEME_DARK_DEFAULT = "#3A3A3A"
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _lighten(hex_color: str, ratio: float) -> str:
    """Mezcla un color hacia blanco (tonos derivados del dorado de marca)."""
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    mixed = [round(channel + (255 - channel) * ratio) for channel in channels]
    return "#" + "".join(f"{channel:02x}" for channel in mixed)


async def _marca_context(db: AsyncSession) -> tuple[dict[str, str], str]:
    """«Tema y marca» (`docs/03` §3.6): textos de encabezado/pie y colores publicados.

    Se lee de Configuración (`templates.theme`); los valores vacíos dejan los
    textos por defecto del layout. Tipografías y logo son fijos del repositorio.
    """
    theme = (await settings_service.get_setting(db, "templates.theme")) or {}
    if not isinstance(theme, dict):
        theme = {}
    marca = {
        key: str(theme[key])
        for key in ("marca_nombre", "marca_subtitulo", "firma_pie")
        if str(theme.get(key) or "").strip()
    }
    if "marca_nombre" in marca:
        marca["nombre"] = marca.pop("marca_nombre")
    if "marca_subtitulo" in marca:
        marca["subtitulo"] = marca.pop("marca_subtitulo")
    gold = str(theme.get("color_dorado") or "")
    dark = str(theme.get("color_oscuro") or "")
    gold = gold if _HEX_RE.match(gold) else THEME_GOLD_DEFAULT
    dark = dark if _HEX_RE.match(dark) else THEME_DARK_DEFAULT
    tema_css = (
        f":root{{--gm:{gold};--gl:{_lighten(gold, 0.45)};--gll:{_lighten(gold, 0.75)};"
        f"--line:{_lighten(gold, 0.85)};--cs:{dark}}}"
    )
    logo_src = await _logo_data_uri(str(theme.get("logo_key") or ""))
    if logo_src:
        # El logo cargado desde el panel reemplaza al `logo.jpg` del layout.
        marca["logo"] = logo_src
    return marca, tema_css


async def _logo_data_uri(logo_key: str) -> str:
    """Logo del tema como data URI (`docs/03` §3.6); sin R2 se usa el del layout.

    El PDF se renderiza sin red (`docs/07` §7.6): el logo viaja incrustado como
    data URI, nunca como URL externa. Cualquier fallo deja el logo del repositorio.
    """
    if not logo_key:
        return ""
    try:
        import base64

        from app.modules.files import service as files_service

        if not files_service.storage_configured():
            return ""
        data = files_service.fetch_bytes(logo_key)
        media = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }
        content_type = next(
            (value for suffix, value in media.items() if logo_key.lower().endswith(suffix)),
            "image/png",
        )
        return f"data:{content_type};base64,{base64.b64encode(data).decode()}"
    except Exception:  # el logo nunca rompe la generación del PDF
        return ""


async def _template_or_404(db: AsyncSession, template_id: int) -> tuple[Template, TemplateVersion]:
    """Plantilla **publicada** con su versión vigente (`AGENTS.md` regla 8)."""
    template = await db.get(Template, template_id)
    if template is None:
        raise ProblemError(404, "not_found", entity="template")
    if template.status != "activa" or template.current_version_id is None:
        raise ProblemError(422, "template_not_published", template=str(template_id))
    version = await db.get(TemplateVersion, template.current_version_id)
    if version is None:
        raise ProblemError(422, "template_not_published", template=str(template_id))
    return template, version


async def _contact_or_none(db: AsyncSession, company: Company, contact_id: int | None) -> Contact | None:
    if contact_id is not None:
        contact = await db.get(Contact, contact_id)
        if contact is None or contact.company_id != company.id:
            raise ProblemError(404, "not_found", entity="contact")
        return contact
    rows = (
        await db.execute(
            select(Contact)
            .where(Contact.company_id == company.id)
            .order_by(Contact.is_primary.desc(), Contact.id)
        )
    ).scalars().all()
    return rows[0] if rows else None


async def _executive_for(db: AsyncSession, lead: Lead | None, user: User) -> tuple[User | None, Any]:
    """Ejecutivo del documento: el del lead o, en su defecto, quien lo genera."""
    if lead is not None and lead.executive_id is not None:
        executive = await db.get(User, lead.executive_id)
    else:
        executive = user
    profile = (
        await db.execute(select(ExecutiveProfile).where(ExecutiveProfile.user_id == executive.id))
    ).scalar_one_or_none() if executive is not None else None
    return executive, profile


class _Line:
    """Una línea de stand ya resuelta (precio de lista, final y snapshot)."""

    def __init__(self, stand: Stand, package: Package | None, snapshot: dict[str, Any]) -> None:
        self.stand = stand
        self.package = package
        self.snapshot = snapshot
        self.list_price = Decimal(snapshot["applied_price"])
        self.final_price = Decimal(snapshot["final_price"])
        self.discount = Decimal(snapshot["discount_pct"])


async def _resolve_lines(
    db: AsyncSession,
    *,
    user: User,
    lines: list[dict[str, Any]],
) -> list[_Line]:
    """Resuelve precios con la regla de `docs/04` §1.8 (una línea = un stand)."""
    max_stands = int(await settings_service.get_numeric_setting(db, "hold.max_stands", 3))
    if len(lines) > max_stands:
        raise ProblemError(422, "validation_error", reason="too_many_lines", max_stands=max_stands)
    is_admin = scope.is_admin(user)
    exec_max_pct = await pricing.exec_max_discount(db)
    resolved: list[_Line] = []
    for item in lines:
        stand = await db.get(Stand, item["stand_id"])
        if stand is None:
            raise ProblemError(404, "not_found", entity="stand")
        package = None
        if item.get("package_id"):
            package = await db.get(Package, item["package_id"])
            if package is None:
                raise ProblemError(404, "not_found", entity="package")
        _base, _final, _discount, snapshot = pricing.resolve_prices(
            stand,
            package,
            item.get("discount_pct"),
            item.get("final_price"),
            is_admin=is_admin,
            exec_max_pct=exec_max_pct,
        )
        resolved.append(_Line(stand, package, snapshot))
    return resolved


def _aggregate_context(lines: list[_Line], currency: str) -> dict[str, Any]:
    """Grupos `stand`, `paquete` y `total` (`docs/07` §5) agregados de las líneas."""
    if not lines:
        return {
            "stand": {
                "codigo": "", "zona": "", "tipo": "", "area_m2": "",
                "precio_base": "", "precio_m2": "", "beneficios_estandar": "",
            },
            "paquete": {"nombre": "", "precio": "", "beneficios": ""},
            "total": {
                "precio_stand": "", "precio_paquete": "", "precio_aplicado": "",
                "descuento": "", "final": "",
            },
        }
    areas = sum(Decimal(str(line.stand.area_m2)) for line in lines)
    stand_base = sum(Decimal(line.snapshot["stand_price"]) for line in lines)
    package_total = sum(
        Decimal(line.snapshot["package_price"]) for line in lines if line.snapshot["package_price"]
    )
    applied = sum(line.list_price for line in lines)
    final = sum(line.final_price for line in lines)
    discount = applied - final
    packages = [line.package for line in lines if line.package is not None]
    return {
        "stand": {
            "codigo": ", ".join(line.stand.code for line in lines),
            "zona": ", ".join(sorted({str(line.stand.zone_id) for line in lines})),
            "tipo": ", ".join(sorted({line.stand.type for line in lines})),
            "area_m2": str(areas.normalize() if areas == areas.to_integral() else areas),
            "precio_base": pricing.money_str(stand_base),
            "precio_m2": pricing.money_str(stand_base / areas) if areas else "",
            "beneficios_estandar": "",  # se rellena en `_data_context`
        },
        "paquete": {
            "nombre": ", ".join(dict.fromkeys(package.name for package in packages)),
            "precio": pricing.money_str(package_total) if packages else "",
            "beneficios": [benefit for package in packages for benefit in package.benefits],
        },
        "total": {
            "precio_stand": pricing.money_str(stand_base),
            "precio_paquete": pricing.money_str(package_total) if packages else "",
            "precio_aplicado": pricing.money_str(applied),
            "descuento": pricing.money_str(discount),
            "final": pricing.money_str(final),
        },
        "moneda": currency,
    }


async def _data_context(
    db: AsyncSession,
    *,
    company: Company,
    contact: Contact | None,
    lead: Lead | None,
    executive: User | None,
    executive_profile: Any,
    code: str,
    lines: list[_Line],
) -> dict[str, Any]:
    """Contexto de variables (`docs/07` §5) con datos ya formateados."""
    organization = await doc_context.organization_context(db)
    event = await doc_context.event_context(db)
    rubro = await doc_context.rubro_name(db, company.rubro_id)
    hold_minutes = int(await settings_service.get_numeric_setting(db, "hold.minutes", 30))
    basic_benefits = (await settings_service.get_setting(db, "stand.basic_benefits")) or []
    aggregates = _aggregate_context(lines, organization["moneda"])
    aggregates["stand"]["beneficios_estandar"] = ", ".join(str(b) for b in basic_benefits)
    context: dict[str, Any] = {
        **organization,
        "evento": event,
        **doc_context.company_context(company, contact, rubro_name=rubro),
        **doc_context.executive_context(executive, executive_profile),
        "bloqueo": {"minutos": hold_minutes},
        "stand": aggregates["stand"],
        "paquete": aggregates["paquete"],
        "total": aggregates["total"],
    }
    context.update(await doc_context.document_context(db, code=code))
    return context


def _assert_contract_clauses(blocks: list[dict[str, Any]], kind: str) -> None:
    """Un contrato con cláusulas vacías no se publica ni se genera (`docs/07` §6.5)."""
    if kind != KIND_CONTRATO:
        return
    for block in blocks:
        if block["tipo"] == templating.BLOCK_CLAUSULA and not block["contenido"].strip():
            raise ProblemError(422, "template_incomplete", reason="clause_empty", block=str(block["id"]))


def _invitacion_blocks_context(blocks: list[dict[str, Any]], data: dict[str, Any]) -> dict[str, Any]:
    """Secciones editables de la invitación comercial (`docs/03` §5.7)."""
    by_id = {block["id"]: block for block in blocks}
    rendered: dict[str, Any] = {}
    for block_id in INVITACION_SECTION_IDS:
        block = by_id.get(block_id)
        if block is None:
            block_type, content = INVITACION_DEFAULTS[block_id]
        else:
            block_type, content = block["tipo"], block["contenido"]
        if block_type == templating.BLOCK_TEXTO:
            content = templating.render_string(content, data, autoescape=False)
            rendered[block_id] = templating.sanitize_html(content)
        else:
            rendered[block_id] = templating.sanitize_html(
                templating.render_string(content, data, autoescape=False)
            )
    return rendered


async def _layout_context_from_snapshot(db: AsyncSession, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Contexto completo del layout a partir del `data_snapshot` guardado."""
    data = snapshot.get("contexto", {})
    organization = {
        "moneda": data.get("moneda", "$us"),
        "remitente": data.get("remitente", {}),
        "sitio": data.get("sitio", {}),
        "condiciones": data.get("condiciones", {}),
    }
    base_per_m2 = await settings_service.get_numeric_setting(db, "pricing.base_per_m2", 0)
    stand_group = dict(data.get("stand", {}))
    stand_group["precio_m2_fmt"] = _fmt_money(Decimal(str(base_per_m2)))
    marca, tema_css = await _marca_context(db)
    return {
        "titulo": snapshot.get("titulo", "EXPOINCO - Documento comercial"),
        "marca": marca,
        "tema_css": tema_css,
        **organization,
        "evento": data.get("evento", {}),
        "empresa": data.get("empresa", {}),
        "contacto": data.get("contacto", {}),
        "ejecutivo": data.get("ejecutivo", {}),
        "documento": data.get("documento", {}),
        "asunto": snapshot.get("asunto", ""),
        "stand": stand_group,
        "paquetes": snapshot.get("paquetes", []),
        "bloques": snapshot.get("bloques", {}),
        "cuerpo_html": snapshot.get("cuerpo_html", ""),
    }


async def _qr_svg(db: AsyncSession) -> str:
    import segno

    site = (await doc_context.organization_context(db))["sitio"]["url"]
    buffer = io.BytesIO()
    segno.make(f"{site}/#plano", error="m").save(
        buffer, kind="svg", xmldecl=False, nl=False, scale=1, border=1,
        dark="#0D0D0D", omitsize=True,
    )
    return buffer.getvalue().decode()


async def _package_cards(db: AsyncSession, currency: str) -> list[dict[str, Any]]:
    """Paquetes activos para el layout `invitacion` (`docs/07` §5)."""
    rows = (
        await db.execute(select(Package).where(Package.active.is_(True)).order_by(Package.sort_order))
    ).scalars().all()
    return [
        {
            "clave": package.name.lower().replace(" ", "_"),
            "nombre": package.name,
            "precio_fmt": _fmt_money(package.price, package.currency or currency),
            "beneficios": list(package.benefits),
        }
        for package in rows
    ]


async def _build_snapshot(
    db: AsyncSession,
    *,
    template: Template,
    blocks: list[dict[str, Any]],
    data: dict[str, Any],
    code: str,
    lines: list[_Line],
) -> dict[str, Any]:
    """`data_snapshot` del documento: bloques ya renderizados, contexto y líneas."""
    if template.kind in INVITATION_KINDS:
        blocks_context = _invitacion_blocks_context(blocks, data)
        cuerpo_html = ""
    else:
        blocks_context = {}
        cuerpo_html = templating.blocks_to_html(blocks, data)
    snapshot: dict[str, Any] = {
        "kind": template.kind,
        "codigo": code,
        "layout": _layout_for(template.kind),
        "page": str((await settings_service.get_setting(db, "document.page")) or PAGE_LETTER),
        "titulo": f"EXPOINCO - {KIND_LABELS.get(template.kind, template.name)}",
        "asunto": f"{KIND_LABELS.get(template.kind, template.name)} — {data['evento']['nombre']}",
        "bloques": blocks_context,
        "cuerpo_html": cuerpo_html,
        "contexto": data,
        "lineas": [
            {
                "stand_id": line.stand.id,
                "stand_code": line.stand.code,
                "package_id": line.package.id if line.package else None,
                "price_snapshot": line.snapshot,
            }
            for line in lines
        ],
    }
    if template.kind in INVITATION_KINDS:
        snapshot["paquetes"] = await _package_cards(db, data["moneda"])
    return snapshot


async def _render_snapshot(db: AsyncSession, snapshot: dict[str, Any]) -> bytes:
    """Renderiza el snapshot con el layout EXPOINCO; `document_overflow` si no cabe."""
    context = await _layout_context_from_snapshot(db, snapshot)
    if snapshot.get("layout") == LAYOUT_INVITACION:
        context["qr_svg"] = await _qr_svg(db)
    try:
        return render_layout(
            str(snapshot.get("layout", LAYOUT_MEMBRETE)),
            context,
            str(snapshot.get("page", PAGE_LETTER)),
        )
    except DocumentOverflowError as exc:
        raise ProblemError(422, "document_overflow") from exc


async def render_template_preview(
    db: AsyncSession, *, template: Template, version: TemplateVersion
) -> tuple[str, bytes]:
    """Vista previa de una plantilla con datos de ejemplo (`docs/03` §3.6)."""
    data = await example_context(db)
    if template.channel == "correo_texto":
        body = templating.normalize_plain_text(version.body) or ""
        subject = templating.render_string(version.subject or "", data, autoescape=False)
        rendered = templating.render_string(body, data, autoescape=False)
        import json

        return (
            "application/json",
            json.dumps({"subject": subject, "body": rendered}, ensure_ascii=False).encode(),
        )
    blocks = templating.normalize_blocks(version.body or [])
    snapshot = await _build_snapshot(
        db,
        template=template,
        blocks=blocks,
        data=data,
        code=str(data["documento"]["codigo"]),
        lines=[],
    )
    return "application/pdf", await _render_snapshot(db, snapshot)


async def example_context(db: AsyncSession) -> dict[str, Any]:
    """Contexto de ejemplo para vistas previas (no son datos de negocio)."""
    organization = await doc_context.organization_context(db)
    event = await doc_context.event_context(db)
    return {
        **organization,
        "evento": event,
        **doc_context.example_company_context(),
        **doc_context.example_executive_context(),
        "bloqueo": {"minutos": 30},
        "stand": {
            "codigo": "A-01, A-02", "zona": "1", "tipo": "interior", "area_m2": "18",
            "precio_base": "1800.00", "precio_m2": "100.00",
            "beneficios_estandar": "Ubicación en el plano oficial y listado de expositores",
        },
        "paquete": {"nombre": "Oro", "precio": "2500.00", "beneficios": ["Logo en la campaña"]},
        "total": {
            "precio_stand": "1800.00", "precio_paquete": "2500.00",
            "precio_aplicado": "2500.00", "descuento": "0.00", "final": "2500.00",
        },
    }


async def create_from_template(
    db: AsyncSession,
    *,
    user: User,
    template_id: int,
    company_id: int,
    contact_id: int | None = None,
    lead_id: int | None = None,
    lines: list[dict[str, Any]] | None = None,
    edited_blocks: list[dict[str, Any]] | None = None,
) -> Document:
    """Asistente «Nuevo documento» (`docs/06` AF-05, `docs/03` §3.7.1).

    Valida permisos (el ejecutivo solo su cartera), el descuento contra el tope
    (`docs/04` §1.8), las reglas de bloques (`docs/07` §6) y que el documento quepa
    en una hoja (`document_overflow`).
    """
    template, version = await _template_or_404(db, template_id)
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    contact = await _contact_or_none(db, company, contact_id)

    lead: Lead | None = None
    if lead_id is not None:
        lead = await scope.get_lead(db, user, lead_id)
        if lead is None:
            raise ProblemError(404, "not_found", entity="lead")
        if lead.company_id != company.id:
            raise ProblemError(422, "validation_error", reason="lead_company_mismatch")

    line_items = list(lines or [])
    if template.kind in INVITATION_KINDS:
        line_items = []
    elif not line_items:
        raise ProblemError(422, "validation_error", reason="lines_required")
    resolved = await _resolve_lines(db, user=user, lines=line_items)

    blocks = templating.normalize_blocks(version.body or [])
    blocks = templating.apply_edits(blocks, edited_blocks)
    _assert_contract_clauses(blocks, template.kind)

    executive, executive_profile = await _executive_for(db, lead, user)
    code = await next_code(db, CODE_PREFIXES.get(template.kind, "D"))
    data = await _data_context(
        db,
        company=company,
        contact=contact,
        lead=lead,
        executive=executive,
        executive_profile=executive_profile,
        code=code,
        lines=resolved,
    )

    snapshot = await _build_snapshot(
        db, template=template, blocks=blocks, data=data, code=code, lines=resolved
    )

    # Se renderiza para validar que cabe en una hoja (`docs/07` §7.5).
    await _render_snapshot(db, snapshot)

    document = Document(
        kind=template.kind,
        lead_id=lead.id if lead is not None else None,
        company_id=company.id,
        contact_id=contact.id if contact is not None else None,
        template_version_id=version.id,
        data_snapshot=snapshot,
        edited_blocks=edited_blocks or None,
        status=STATUS_GENERADO,
        code=code,
        created_by_kind="usuario",
        created_by=user.id,
        created_at=utc_now(),
    )
    db.add(document)
    await db.flush()
    return document


# ----------------------------------------------------------------- PDF y acciones


async def render_pdf(db: AsyncSession, document_id: int) -> bytes:
    """Genera el PDF del documento. Si no cabe en una hoja, `document_overflow`."""
    document = await db.get(Document, document_id)
    if document is None:
        raise ProblemError(404, "not_found", entity="document")
    if document.status == STATUS_ANULADO:
        raise ProblemError(409, "conflict", reason="document_void")

    if document.template_version_id is None or not (document.data_snapshot or {}).get("layout"):
        context = await _constancia_context(db, document.data_snapshot or {})
        try:
            return render_layout(LAYOUT_MEMBRETE, context, PAGE_LETTER)
        except DocumentOverflowError as exc:
            raise ProblemError(422, "document_overflow") from exc
    return await _render_snapshot(db, document.data_snapshot or {})


async def send_document(db: AsyncSession, *, user: User, document_id: int) -> dict[str, Any]:
    """«Enviar por correo» (`docs/06` AF-05 paso 7): cola `documento` y aviso a n8n."""
    from app.modules.outbound import service as outbound_service

    document = await get_document_for(db, user, document_id)
    if document.status != STATUS_GENERADO:
        raise ProblemError(409, "conflict", reason="document_not_generado")
    contact = await db.get(Contact, document.contact_id) if document.contact_id else None
    address = (contact.email if contact else None) or None
    if not address:
        raise ProblemError(422, "validation_error", reason="no_email")

    company = await db.get(Company, document.company_id)
    reason = await outbound_service.suppression_reason_for(
        db, to_address=address, contact_id=document.contact_id, company_id=document.company_id
    )
    if reason is not None:
        raise ProblemError(422, "suppressed" if reason == "suppression" else "do_not_contact")

    lead = await db.get(Lead, document.lead_id) if document.lead_id else None
    executive, profile = await _executive_for(db, lead, user)
    reply_to = (getattr(profile, "public_email", None) or getattr(executive, "email", None)) or None

    snapshot = document.data_snapshot or {}
    label = KIND_LABELS.get(document.kind, document.kind)
    event = await doc_context.event_context(db)
    saludo = _saludo(contact, company) if company else ""
    subject = f"{label} {document.code} — {event['nombre']}"
    sender = str(
        snapshot.get("contexto", {}).get("remitente", {}).get("razon_social")
        or doc_context.LEGAL_NAME_DEFAULT
    )
    body = (
        f"{saludo}:\n\nLe enviamos adjunto el documento {document.code} ({label}).\n\n"
        f"{sender}"
    )
    sent_count = (
        await db.execute(
            select(func.count()).select_from(_outbound_model()).where(
                _outbound_model().document_id == document_id
            )
        )
    ).scalar_one()
    idempotency_key = (
        f"documento:{document_id}" if sent_count == 0 else f"documento:{document_id}:{sent_count}"
    )
    message = await outbound_service.enqueue(
        db,
        kind=outbound_service.KIND_DOCUMENTO,
        to_address=address,
        subject=subject,
        body=body,
        idempotency_key=idempotency_key,
        company_id=document.company_id,
        contact_id=document.contact_id,
        lead_id=document.lead_id,
        document_id=document.id,
        reply_to=reply_to,
    )
    await outbound_service.notify_outbound_ready(db)
    return {
        "document_id": document.id,
        "status": document.status,
        "outbound_id": message.id if message is not None else None,
        "to": address,
        "subject": subject,
    }


def _outbound_model() -> Any:
    from app.modules.outbound.models import OutboundMessage

    return OutboundMessage


async def void_document(db: AsyncSession, *, user: User, document_id: int) -> Document:
    """Anula el documento y cancela sus envíos pendientes (solo administrador)."""
    document = await db.get(Document, document_id)
    if document is None:
        raise ProblemError(404, "not_found", entity="document")
    if document.status == STATUS_ANULADO:
        raise ProblemError(409, "conflict", reason="document_void")
    document.status = STATUS_ANULADO
    from app.modules.outbound import service as outbound_service

    messages = (
        await db.execute(
            select(_outbound_model()).where(
                _outbound_model().document_id == document_id,
                _outbound_model().status == outbound_service.STATUS_EN_COLA,
            )
        )
    ).scalars().all()
    for message in messages:
        message.status = outbound_service.STATUS_CANCELADO
        message.error = "document_void"
    await db.flush()
    return document


async def get_document_for(db: AsyncSession, user: User, document_id: int) -> Document:
    """Documento visible para el usuario (el ejecutivo solo de su cartera)."""
    document = await db.get(Document, document_id)
    if document is None:
        raise ProblemError(404, "not_found", entity="document")
    if not scope.is_admin(user):
        visible = await scope.get_company(db, user, document.company_id)
        if visible is None:
            raise ProblemError(404, "not_found", entity="document")
    return document


def document_out(document: Document) -> dict[str, Any]:
    return {
        "id": document.id,
        "kind": document.kind,
        "code": document.code,
        "company_id": document.company_id,
        "contact_id": document.contact_id,
        "lead_id": document.lead_id,
        "template_version_id": document.template_version_id,
        "status": document.status,
        "created_by_kind": document.created_by_kind,
        "created_by": document.created_by,
        "created_at": document.created_at.isoformat() if document.created_at else None,
        "sent_at": document.sent_at.isoformat() if document.sent_at else None,
        "data_snapshot": document.data_snapshot,
    }
