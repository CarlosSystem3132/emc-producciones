"""Capa única de filtrado por propietario (`docs/04` §5).

Todo recurso comercial pasa por aquí: el administrador ve todo y el ejecutivo
solo lo propio (empresa con `owner_executive_id` o recurso con `executive_id`).
Cada recurso nuevo exige pruebas negativas entre ejecutivos.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Contact
from app.modules.documents.models import Document
from app.modules.leads.models import Activity, Lead
from app.modules.reservations.models import Reservation
from app.modules.users.models import User


def is_admin(user: User) -> bool:
    return user.role == "admin"


def _owned_company_ids(user: User) -> Select[Any]:
    """Subconsulta única de las empresas de la cartera del ejecutivo."""
    return select(Company.id).where(Company.owner_executive_id == user.id)


def _owned_lead_ids(user: User) -> Select[Any]:
    """Subconsulta única de leads propios o de empresas de la cartera."""
    return select(Lead.id).where(
        or_(Lead.executive_id == user.id, Lead.company_id.in_(_owned_company_ids(user)))
    )


#: Consulta de SQLAlchemy en cualquiera de sus formas (`select(Entidad)` o
#: `select(Entidad, Otra)`). Los filtros conservan y devuelven la misma consulta.
_Stmt = Any


def companies(user: User, stmt: _Stmt) -> _Stmt:
    if is_admin(user):
        return stmt
    return stmt.where(Company.owner_executive_id == user.id)


def leads(user: User, stmt: _Stmt) -> _Stmt:
    """El ejecutivo solo ve leads propios o de empresas de su cartera (`docs/04` §5)."""
    if is_admin(user):
        return stmt
    return stmt.where(or_(Lead.executive_id == user.id, Lead.company_id.in_(_owned_company_ids(user))))


def reservations(user: User, stmt: _Stmt) -> _Stmt:
    if is_admin(user):
        return stmt
    return stmt.where(Reservation.lead_id.in_(_owned_lead_ids(user)))


def contacts(user: User, stmt: _Stmt) -> _Stmt:
    """El ejecutivo solo ve contactos de empresas de su cartera (`docs/04` §5)."""
    if is_admin(user):
        return stmt
    return stmt.where(Contact.company_id.in_(_owned_company_ids(user)))


def activities(user: User, stmt: _Stmt) -> _Stmt:
    if is_admin(user):
        return stmt
    return stmt.where(Activity.company_id.in_(_owned_company_ids(user)))


def documents(user: User, stmt: _Stmt) -> _Stmt:
    """El ejecutivo solo ve documentos de empresas de su cartera (`docs/04` §5)."""
    if is_admin(user):
        return stmt
    return stmt.where(Document.company_id.in_(_owned_company_ids(user)))


async def get_company(db: AsyncSession, user: User, company_id: int) -> Company | None:
    stmt = companies(user, select(Company).where(Company.id == company_id))
    return cast("Company | None", (await db.execute(stmt)).scalar_one_or_none())


async def get_lead(db: AsyncSession, user: User, lead_id: int) -> Lead | None:
    stmt = leads(user, select(Lead).where(Lead.id == lead_id))
    return cast("Lead | None", (await db.execute(stmt)).scalar_one_or_none())


async def get_reservation(db: AsyncSession, user: User, reservation_id: int) -> Reservation | None:
    stmt = reservations(user, select(Reservation).where(Reservation.id == reservation_id))
    return cast("Reservation | None", (await db.execute(stmt)).scalar_one_or_none())
