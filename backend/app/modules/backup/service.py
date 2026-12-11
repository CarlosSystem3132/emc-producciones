"""Respaldo manual de los datos comerciales (`docs/03` §3.12 y §4.5).

Decisión del dueño (`docs/09` §17): no hay respaldos automáticos. El
administrador y el ejecutivo descargan desde el panel un libro de Excel con sus
datos comerciales — empresas, contactos, oportunidades, reservas y ventas — y
el ejecutivo solo descarga su cartera (`core/scope.py`).

Solo lectura: no hay reglas de negocio ni escrituras en este módulo.
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.clock import utc_now
from app.modules.companies.models import Company, Contact, Rubro
from app.modules.leads.models import Lead, LeadItem
from app.modules.packages.models import Package
from app.modules.reservations.models import Reservation
from app.modules.stands.models import Stand
from app.modules.users.models import User

SHEETS = ("resumen", "empresas", "contactos", "oportunidades", "reservas", "ventas")


def _iso(value: datetime | None) -> str:
    return value.isoformat() if value is not None else ""


async def _companies_sheet(db: AsyncSession, user: User) -> list[list[Any]]:
    stmt = scope.companies(
        user,
        select(Company, Rubro.name, User.full_name)
        .outerjoin(Rubro, Rubro.id == Company.rubro_id)
        .outerjoin(User, User.id == Company.owner_executive_id)
        .order_by(Company.id),
    )
    rows: list[list[Any]] = []
    for company, rubro_name, owner_name in (await db.execute(stmt)).all():
        rows.append(
            [
                company.id,
                company.legal_name,
                company.tax_id or "",
                rubro_name or "",
                company.country,
                company.department or "",
                company.city or "",
                company.website or "",
                company.origin,
                company.status,
                company.contact_status,
                "sí" if company.do_not_contact else "no",
                owner_name or "",
                _iso(company.created_at),
                _iso(company.invited_at),
            ]
        )
    return rows


async def _contacts_sheet(db: AsyncSession, user: User) -> list[list[Any]]:
    stmt = scope.contacts(
        user,
        select(Contact, Company.legal_name)
        .join(Company, Company.id == Contact.company_id)
        .order_by(Contact.company_id, Contact.id),
    )
    return [
        [
            contact.id,
            legal_name,
            contact.full_name or "",
            contact.position or "",
            contact.email or "",
            contact.whatsapp_e164 or "",
            contact.phone or "",
            "sí" if contact.is_primary else "no",
            "sí" if contact.email_valid else "no",
        ]
        for contact, legal_name in (await db.execute(stmt)).all()
    ]


async def _lead_stand_codes(db: AsyncSession, lead_ids: list[int]) -> dict[int, list[str]]:
    if not lead_ids:
        return {}
    rows = (
        await db.execute(
            select(LeadItem.lead_id, Stand.code)
            .join(Stand, Stand.id == LeadItem.stand_id)
            .where(LeadItem.lead_id.in_(lead_ids))
            .order_by(LeadItem.lead_id, Stand.code)
        )
    ).all()
    codes: dict[int, list[str]] = {}
    for lead_id, code in rows:
        codes.setdefault(lead_id, []).append(code)
    return codes


async def _opportunities_sheet(db: AsyncSession, user: User) -> list[list[Any]]:
    stmt = scope.leads(
        user,
        select(Lead, Company.legal_name, User.full_name)
        .join(Company, Company.id == Lead.company_id)
        .outerjoin(User, User.id == Lead.executive_id)
        .order_by(Lead.id),
    )
    records = (await db.execute(stmt)).all()
    stand_codes = await _lead_stand_codes(db, [lead.id for lead, _c, _e in records])
    return [
        [
            lead.code,
            legal_name,
            lead.stage,
            lead.origin,
            executive_name or "",
            ", ".join(stand_codes.get(lead.id, [])),
            _iso(lead.first_contact_at),
            _iso(lead.last_activity_at),
            _iso(lead.next_action_at),
            _iso(lead.created_at),
            lead.message or "",
        ]
        for lead, legal_name, executive_name in records
    ]


async def _reservation_rows(
    db: AsyncSession, user: User, *, only_sold: bool
) -> list[list[Any]]:
    stmt = scope.reservations(
        user,
        select(
            Reservation,
            Stand.code,
            Lead.code,
            Company.legal_name,
            Package.name,
            User.full_name,
        )
        .join(Stand, Stand.id == Reservation.stand_id)
        .join(Lead, Lead.id == Reservation.lead_id)
        .join(Company, Company.id == Lead.company_id)
        .outerjoin(Package, Package.id == Reservation.package_id)
        .outerjoin(User, User.id == Reservation.executive_id)
        .order_by(Reservation.id),
    )
    if only_sold:
        stmt = stmt.where(Reservation.status == "vendido")
    return [
        [
            reservation.id,
            stand_code,
            lead_code,
            legal_name,
            package_name or "Stand con paquete básico",
            executive_name or "",
            reservation.status,
            _iso(reservation.reserved_at),
            _iso(reservation.sold_at),
            float(reservation.total_amount or 0),
            float(reservation.advance_amount or 0),
            reservation.currency,
        ]
        for reservation, stand_code, lead_code, legal_name, package_name, executive_name in (
            await db.execute(stmt)
        ).all()
    ]


async def build_backup(db: AsyncSession, user: User) -> bytes:
    """Arma el libro de Excel con los datos comerciales visibles para `user`."""
    workbook = Workbook()
    sheets: list[tuple[str, list[str], list[list[Any]]]] = [
        (
            "resumen",
            ["Campo", "Valor"],
            [
                ["Generado", _iso(utc_now())],
                ["Usuario", user.email],
                ["Rol", user.role],
                ["Alcance", "completo" if scope.is_admin(user) else "cartera propia"],
            ],
        ),
        (
            "empresas",
            [
                "ID", "Razón social", "NIT", "Rubro", "País", "Departamento", "Ciudad",
                "Sitio web", "Origen", "Estado", "Contacto", "No contactar", "Ejecutivo",
                "Creada", "Invitada",
            ],
            await _companies_sheet(db, user),
        ),
        (
            "contactos",
            [
                "ID", "Empresa", "Nombre", "Cargo", "Correo", "WhatsApp", "Teléfono",
                "Principal", "Correo válido",
            ],
            await _contacts_sheet(db, user),
        ),
        (
            "oportunidades",
            [
                "Código", "Empresa", "Etapa", "Origen", "Ejecutivo", "Stands",
                "Primer contacto", "Última actividad", "Próxima acción", "Creada", "Mensaje",
            ],
            await _opportunities_sheet(db, user),
        ),
        (
            "reservas",
            [
                "ID", "Stand", "Oportunidad", "Empresa", "Paquete", "Ejecutivo", "Estado",
                "Reservada", "Vendida", "Monto total", "Anticipo", "Moneda",
            ],
            await _reservation_rows(db, user, only_sold=False),
        ),
        (
            "ventas",
            [
                "ID", "Stand", "Oportunidad", "Empresa", "Paquete", "Ejecutivo", "Fecha de venta",
                "Monto total", "Anticipo", "Moneda",
            ],
            [
                [row[0], row[1], row[2], row[3], row[4], row[5], row[8], row[9], row[10], row[11]]
                for row in await _reservation_rows(db, user, only_sold=True)
            ],
        ),
    ]

    first = True
    for title, headers, rows in sheets:
        sheet = workbook.active if first else workbook.create_sheet()
        first = False
        sheet.title = title
        sheet.append(headers)
        for row in rows:
            sheet.append(row)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def filename(user: User) -> str:
    today = utc_now().date().isoformat()
    prefix = "respaldo-emc" if scope.is_admin(user) else "mis-datos-emc"
    return f"{prefix}-{today}.xlsx"
