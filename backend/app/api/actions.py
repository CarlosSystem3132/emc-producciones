"""Acciones compartidas entre los paneles de administrador y ejecutivo.

El administrador actúa sobre todo; el ejecutivo solo sobre lo suyo: el filtro
se aplica en la capa de repositorio (`app/repositories/scope.py`).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ProblemError
from app.models import (
    Activity,
    Company,
    Lead,
    Package,
    Reservation,
    Stand,
    User,
)
from app.repositories import scope
from app.services import audit as audit_service
from app.services import companies as companies_service
from app.services import leads as leads_service
from app.services import settings as settings_service
from app.services import stands as stands_service


async def exec_max_discount(db: AsyncSession) -> Decimal:
    value = await settings_service.get_numeric_setting(db, "discount.exec_max_pct", 0)
    return Decimal(str(value))


async def hold_minutes(db: AsyncSession) -> int:
    value = await settings_service.get_numeric_setting(db, "hold.minutes", 30)
    return int(value)


# ----------------------------- empresas -----------------------------


async def patch_company(
    db: AsyncSession, user: User, company_id: int, payload: dict[str, Any]
) -> Company:
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    new_owner = payload.get("owner_executive_id")
    if user.role != "admin" and new_owner is not None and new_owner != user.id:
        raise ProblemError(403, "forbidden_role")

    for field in ("legal_name", "country", "department", "city", "rubro_id", "tax_id",
                  "website", "social", "owner_executive_id", "status"):
        if field in payload and payload[field] is not None:
            setattr(company, field, payload[field])
    if payload.get("legal_name"):
        company.normalized_name = companies_service.normalize_name(payload["legal_name"])
    audit_service.record(
        db, action="empresa_editada", entity="company", entity_id=company.id,
        actor_user_id=user.id, diff={k: str(v) for k, v in payload.items() if v is not None},
    )
    await db.commit()
    await db.refresh(company)
    return company


async def do_not_contact(
    db: AsyncSession, user: User, company_id: int, reason: str | None
) -> Company:
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    await companies_service.mark_do_not_contact(
        db, company, actor_user_id=user.id, reason=reason
    )
    await db.refresh(company)
    return company


async def create_company(
    db: AsyncSession, user: User, payload: dict[str, Any], *, origin: str
) -> tuple[Company, list[tuple[int, Decimal | None, dict[str, Any]]]]:
    contact_in = payload.get("contact")
    contact_data: dict[str, Any] | None = None
    if contact_in is not None and hasattr(contact_in, "model_dump"):
        contact_data = contact_in.model_dump()
    elif isinstance(contact_in, dict):
        contact_data = contact_in
    company = await companies_service.create_company(
        db,
        legal_name=payload["legal_name"],
        country=payload["country"],
        origin=origin,
        created_by=user.id,
        owner_executive_id=payload.get("owner_executive_id")
        or (user.id if user.role != "admin" else None),
        rubro_id=payload.get("rubro_id"),
        department=payload.get("department"),
        city=payload.get("city"),
        tax_id=payload.get("tax_id"),
        website=payload.get("website"),
        social=payload.get("social"),
        contact=contact_data,
    )
    matches = await find_and_register_duplicates(db, company)
    await db.commit()
    await db.refresh(company)
    return company, matches


async def find_and_register_duplicates(
    db: AsyncSession, company: Company
) -> list[tuple[int, Decimal | None, dict[str, Any]]]:
    """Detecta duplicados de una empresa nueva y registra los candidatos."""
    from app.models import Contact
    from app.services.duplicates import find_duplicate_signals, register_candidates

    contacts = (
        await db.execute(select(Contact).where(Contact.company_id == company.id))
    ).scalars()
    matches = await find_duplicate_signals(
        db,
        legal_name=company.legal_name,
        normalized_name=company.normalized_name,
        tax_id=company.tax_id,
        emails=[c.email for c in contacts if c.email],
        phones=[p for c in contacts for p in (c.whatsapp_e164, c.phone) if p],
        exclude_company_ids={company.id},
    )
    if matches:
        await register_candidates(db, company_a=company.id, matches=matches)
    return matches


# ----------------------------- oportunidades -----------------------------


async def get_lead_or_404(db: AsyncSession, user: User, lead_id: int) -> Lead:
    lead = await scope.get_lead(db, user, lead_id)
    if lead is None:
        raise ProblemError(404, "not_found", entity="lead")
    return lead


async def patch_lead(db: AsyncSession, user: User, lead_id: int, payload: dict[str, Any]) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    for field in ("message", "next_action_at", "contact_id"):
        if field in payload and payload[field] is not None:
            setattr(lead, field, payload[field])
    lead.last_activity_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(lead)
    return lead


async def add_activity(
    db: AsyncSession, user: User, lead_id: int, payload: dict[str, Any]
) -> Activity:
    lead = await get_lead_or_404(db, user, lead_id)
    return await leads_service.register_activity(
        db, lead,
        user_id=user.id,
        activity_type=payload["type"],
        summary=payload["summary"],
        next_action_at=payload.get("next_action_at"),
    )


async def first_contact(db: AsyncSession, user: User, lead_id: int) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    return await leads_service.first_contact(db, lead, user_id=user.id)


async def change_stage(
    db: AsyncSession, user: User, lead_id: int, stage: str, reason: str | None
) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    leads_service.set_stage(lead, stage, reason=reason)
    audit_service.record(
        db, action="lead_etapa", entity="lead", entity_id=lead.id,
        actor_user_id=user.id, diff={"stage": stage, "reason": reason},
    )
    await db.commit()
    await db.refresh(lead)
    return lead


async def discard_lead(db: AsyncSession, user: User, lead_id: int, reason: str) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    active = await db.execute(
        select(Reservation).where(
            Reservation.lead_id == lead.id, Reservation.status.in_(("reservado", "vendido"))
        )
    )
    if active.scalars().first() is not None:
        raise ProblemError(409, "has_active_reservation")
    return await leads_service.discard(db, lead, user_id=user.id, reason=reason)


# ----------------------------- reservas -----------------------------


async def get_reservation_or_404(db: AsyncSession, user: User, reservation_id: int) -> Reservation:
    reservation = await scope.get_reservation(db, user, reservation_id)
    if reservation is None:
        raise ProblemError(404, "not_found", entity="reservation")
    return reservation


async def sell_reservation(
    db: AsyncSession, user: User, reservation_id: int, payload: dict[str, Any]
) -> Reservation:
    reservation = await get_reservation_or_404(db, user, reservation_id)
    if reservation.status != "reservado":
        raise ProblemError(409, "conflict", reason="not_reservado")
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    return await stands_service.sell_reservation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
        total_amount=payload["total_amount"],
        advance_amount=payload.get("advance_amount"),
        proof_key=payload.get("proof_key"),
        contract_key=payload.get("contract_key"),
        notes=payload.get("notes"),
    )


async def release_reservation(
    db: AsyncSession, user: User, reservation_id: int, payload: dict[str, Any]
) -> None:
    reservation = await get_reservation_or_404(db, user, reservation_id)
    if reservation.status != "reservado":
        raise ProblemError(409, "conflict", reason="not_reservado")
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    await stands_service.release_reservation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
        reason=payload["reason"], to_stage=payload.get("stage", "descartado"),
    )


async def reserve_stand(
    db: AsyncSession, user: User, stand_id: int, payload: dict[str, Any]
) -> Reservation:
    stand = await db.get(Stand, stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, payload["lead_id"])
    if user.role != "admin" and lead.executive_id != user.id:
        raise ProblemError(404, "not_found", entity="lead")
    package = None
    if payload.get("package_id") is not None:
        package = await db.get(Package, payload["package_id"])
        if package is None or not package.active:
            raise ProblemError(422, "validation_error", reason="package_not_available")
    return await stands_service.reserve_stand(
        db, stand, lead,
        executive_id=user.id, package=package,
        discount_pct=payload.get("discount_pct"), final_price=payload.get("final_price"),
        is_admin=user.role == "admin", exec_max_pct=await exec_max_discount(db),
        notes=payload.get("notes"),
    )
