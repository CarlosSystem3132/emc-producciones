"""Reportes del administrador (`docs/03` §3.11).

Agregación de lectura sobre las tablas del dominio: ocupación (estado, zona y
tipo), ventas (monto, anticipos, por paquete, ejecutivo y rubro), seguimiento y
embudo, desempeño por ejecutivo y origen de leads. Los filtros de fecha aplican
a la creación de la oportunidad (`leads.created_at`) y a la fecha de venta
(`reservations.sold_at`); los filtros de ejecutivo, rubro y país se aplican a
ambos. El «Exportar CSV» lo arma el panel con estos mismos datos.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Rubro
from app.modules.dashboard.service import OPEN_STAGES, occupancy
from app.modules.leads.models import Lead
from app.modules.packages.models import Package
from app.modules.reservations.models import Reservation
from app.modules.users.models import ExecutiveProfile, User


def _lead_stmt(
    *,
    since: datetime | None,
    until: datetime | None,
    executive_id: int | None,
    rubro_id: int | None,
    country: str | None,
):
    stmt = select(Lead, Company.rubro_id, Company.country).join(
        Company, Company.id == Lead.company_id
    )
    if since is not None:
        stmt = stmt.where(Lead.created_at >= since)
    if until is not None:
        stmt = stmt.where(Lead.created_at <= until)
    if executive_id is not None:
        stmt = stmt.where(Lead.executive_id == executive_id)
    if rubro_id is not None:
        stmt = stmt.where(Company.rubro_id == rubro_id)
    if country is not None:
        stmt = stmt.where(Company.country == country)
    return stmt


def _sales_stmt(
    *,
    since: datetime | None,
    until: datetime | None,
    executive_id: int | None,
    rubro_id: int | None,
    country: str | None,
):
    stmt = (
        select(Reservation, Lead.executive_id, Company.rubro_id, Company.country, Package.name)
        .join(Lead, Lead.id == Reservation.lead_id)
        .join(Company, Company.id == Lead.company_id)
        .outerjoin(Package, Package.id == Reservation.package_id)
        .where(Reservation.status == "vendido")
    )
    if since is not None:
        stmt = stmt.where(Reservation.sold_at >= since)
    if until is not None:
        stmt = stmt.where(Reservation.sold_at <= until)
    if executive_id is not None:
        stmt = stmt.where(Lead.executive_id == executive_id)
    if rubro_id is not None:
        stmt = stmt.where(Company.rubro_id == rubro_id)
    if country is not None:
        stmt = stmt.where(Company.country == country)
    return stmt


async def sales_section(db: AsyncSession, **filters: Any) -> dict[str, Any]:
    """Ventas: monto, anticipos y desgloses por paquete, ejecutivo y rubro."""
    rows = (await db.execute(_sales_stmt(**filters))).all()
    rubro_names = {
        rubro_id: name
        for rubro_id, name in (await db.execute(select(Rubro.id, Rubro.name))).all()
    }
    by_package: dict[str, dict[str, Any]] = {}
    by_executive: dict[int, dict[str, Any]] = {}
    by_rubro: dict[int, dict[str, Any]] = {}
    count = 0
    amount = 0.0
    advance = 0.0
    for reservation, executive_id, rubro_id, _country, package_name in rows:
        count += 1
        row_amount = float(reservation.total_amount or 0)
        amount += row_amount
        advance += float(reservation.advance_amount or 0)
        package_slot = by_package.setdefault(
            package_name or "Stand con paquete básico", {"sales": 0, "amount": 0.0}
        )
        package_slot["sales"] += 1
        package_slot["amount"] += row_amount
        if executive_id is not None:
            exec_slot = by_executive.setdefault(executive_id, {"sales": 0, "amount": 0.0})
            exec_slot["sales"] += 1
            exec_slot["amount"] += row_amount
        if rubro_id is not None:
            rubro_slot = by_rubro.setdefault(rubro_id, {"sales": 0, "amount": 0.0})
            rubro_slot["sales"] += 1
            rubro_slot["amount"] += row_amount

    names = {
        user_id: full_name
        for user_id, full_name in (
            await db.execute(select(User.id, User.full_name).where(User.role == "ejecutivo"))
        ).all()
    }
    return {
        "count": count,
        "amount": round(amount, 2),
        "advance": round(advance, 2),
        "by_package": [
            {"package": name, **slot} for name, slot in sorted(by_package.items())
        ],
        "by_executive": [
            {"user_id": user_id, "full_name": names.get(user_id, f"Usuario #{user_id}"), **slot}
            for user_id, slot in sorted(by_executive.items())
        ],
        "by_rubro": [
            {"rubro_id": rubro_id, "name": rubro_names.get(rubro_id, "Sin rubro"), **slot}
            for rubro_id, slot in sorted(by_rubro.items())
        ],
    }


async def funnel_section(db: AsyncSession, **filters: Any) -> dict[str, Any]:
    """Seguimiento y embudo: oportunidades por etapa y origen de leads."""
    rows = (await db.execute(_lead_stmt(**filters))).all()
    funnel: dict[str, int] = {}
    origins: dict[str, int] = {}
    for lead, _rubro_id, _country in rows:
        funnel[lead.stage] = funnel.get(lead.stage, 0) + 1
        origins[lead.origin] = origins.get(lead.origin, 0) + 1
    return {"funnel": funnel, "origins": origins}


async def executives_section(db: AsyncSession, **filters: Any) -> list[dict[str, Any]]:
    """Desempeño por ejecutivo (`docs/03` §3.11): oportunidades, primer contacto, ventas y meta."""
    lead_rows = (await db.execute(_lead_stmt(**filters))).all()
    sales_rows = (await db.execute(_sales_stmt(**filters))).all()

    per_exec: dict[int, dict[str, Any]] = {}
    contact_seconds: dict[int, list[float]] = {}
    for lead, _rubro_id, _country in lead_rows:
        if lead.executive_id is None:
            continue
        slot = per_exec.setdefault(
            lead.executive_id,
            {"opportunities": 0, "open_leads": 0, "sales": 0, "sales_amount": 0.0},
        )
        slot["opportunities"] += 1
        if lead.stage in OPEN_STAGES:
            slot["open_leads"] += 1
        if lead.first_contact_at is not None and lead.created_at is not None:
            seconds = (lead.first_contact_at - lead.created_at).total_seconds()
            contact_seconds.setdefault(lead.executive_id, []).append(seconds)
    for reservation, executive_id, _rubro_id, _country, _package in sales_rows:
        if executive_id is None:
            continue
        slot = per_exec.setdefault(
            executive_id,
            {"opportunities": 0, "open_leads": 0, "sales": 0, "sales_amount": 0.0},
        )
        slot["sales"] += 1
        slot["sales_amount"] += float(reservation.total_amount or 0)

    users = {
        user_id: (full_name, goal)
        for user_id, full_name, goal in (
            await db.execute(
                select(User.id, User.full_name, ExecutiveProfile.sales_goal)
                .outerjoin(ExecutiveProfile, ExecutiveProfile.user_id == User.id)
                .where(User.role == "ejecutivo")
            )
        ).all()
    }
    for user_id, (full_name, goal) in users.items():
        slot = per_exec.setdefault(
            user_id, {"opportunities": 0, "open_leads": 0, "sales": 0, "sales_amount": 0.0}
        )
        slot["full_name"] = full_name
        slot["sales_goal"] = goal

    result: list[dict[str, Any]] = []
    for user_id, slot in sorted(per_exec.items(), key=lambda item: item[1].get("full_name", "")):
        samples = contact_seconds.get(user_id, [])
        result.append(
            {
                "user_id": user_id,
                "full_name": slot.get("full_name", f"Usuario #{user_id}"),
                "opportunities": slot["opportunities"],
                "open_leads": slot["open_leads"],
                "first_contact_hours": (
                    round(sum(samples) / len(samples) / 3600, 1) if samples else None
                ),
                "sales": slot["sales"],
                "sales_amount": round(slot["sales_amount"], 2),
                "sales_goal": slot.get("sales_goal"),
            }
        )
    return result


async def executive_report(
    db: AsyncSession,
    user: User,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, Any]:
    """«Mis reportes» (`docs/03` §4.5): ocupación general (lectura), mis
    oportunidades por etapa, mis ventas y mi progreso frente a la meta."""
    filters: dict[str, Any] = {
        "since": since,
        "until": until,
        "executive_id": user.id,
        "rubro_id": None,
        "country": None,
    }
    funnel = await funnel_section(db, **filters)
    profile = (
        await db.execute(
            select(ExecutiveProfile).where(ExecutiveProfile.user_id == user.id)
        )
    ).scalar_one_or_none()
    sales = await sales_section(db, **filters)
    return {
        "occupancy": await occupancy(db),
        "sales": sales,
        "funnel": funnel["funnel"],
        "origins": funnel["origins"],
        "sales_goal": profile.sales_goal if profile is not None else None,
    }


async def report(
    db: AsyncSession,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
    executive_id: int | None = None,
    rubro_id: int | None = None,
    country: str | None = None,
) -> dict[str, Any]:
    """Todo lo que muestra «Reportes» (`docs/03` §3.11) con los filtros dados."""
    filters: dict[str, Any] = {
        "since": since,
        "until": until,
        "executive_id": executive_id,
        "rubro_id": rubro_id,
        "country": country,
    }
    funnel = await funnel_section(db, **filters)
    return {
        "filters": {
            "since": since.isoformat() if since else None,
            "until": until.isoformat() if until else None,
            "executive_id": executive_id,
            "rubro_id": rubro_id,
            "country": country,
        },
        "occupancy": await occupancy(db),
        "sales": await sales_section(db, **filters),
        "funnel": funnel["funnel"],
        "origins": funnel["origins"],
        "executives": await executives_section(db, **filters),
    }
