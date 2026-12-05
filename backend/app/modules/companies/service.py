"""service del módulo `companies`."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies import repository
from app.modules.companies.models import Company
from app.modules.duplicates import service as duplicates_service
from app.modules.users.models import User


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
        company.normalized_name = repository.normalize_name(payload["legal_name"])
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
    await repository.mark_do_not_contact(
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
    company = await repository.create_company(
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
    matches = await duplicates_service.register_company_candidates(db, company)
    await db.commit()
    await db.refresh(company)
    return company, matches
