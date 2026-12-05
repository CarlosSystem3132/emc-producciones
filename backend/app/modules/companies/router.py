"""Rutas HTTP del módulo `companies` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.companies import repository
from app.modules.companies.models import Company
from app.modules.companies.schemas import BulkReassign, CompanyCreate, CompanyPatch, DoNotContact, company_out
from app.modules.companies.service import create_company, do_not_contact, patch_company
from app.modules.users.models import User


admin_router = APIRouter(prefix="/v1/admin", tags=["admin-empresas"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-empresas"])


AdminUser = Depends(require_roles("admin"))

_SEGUIMIENTO_STAGES = (
    "sin_seguimiento", "invitada", "nuevo", "contactado", "interesado",
    "propuesta_enviada", "negociacion", "reservado", "vendido", "descartado",
)


@admin_router.get("/companies")
async def admin_list_companies(
    db: DbSession,
    user: User = AdminUser,
    seguimiento: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(
        db, scope.companies(user, select(Company)), Company, cursor, limit
    )
    seguimientos = await repository.compute_seguimientos(db, rows)
    items = [company_out(c, seguimientos.get(c.id)) for c in rows]
    if seguimiento is not None:
        if seguimiento not in _SEGUIMIENTO_STAGES:
            raise ProblemError(422, "validation_error", reason="unknown_seguimiento")
        items = [i for i in items if i["seguimiento"] == seguimiento]
    return page_dict(items, next_cursor)


@admin_router.post("/companies", status_code=201)
async def admin_create_company(
    payload: CompanyCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    company, matches = await create_company(
        db, user, payload.model_dump(), origin="carga_admin"
    )
    seguimientos = await repository.compute_seguimientos(db, [company])
    return {
        **company_out(company, seguimientos.get(company.id)),
        "duplicate_candidates": [
            {"company_id": m[0], "score": str(m[1]), **m[2]} for m in matches
        ],
    }


@admin_router.patch("/companies/{company_id}")
async def admin_patch_company(
    company_id: int, payload: CompanyPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    company = await patch_company(db, user, company_id, payload.model_dump(exclude_none=True))
    seguimientos = await repository.compute_seguimientos(db, [company])
    return company_out(company, seguimientos.get(company.id))


@admin_router.post("/companies/{company_id}/do-not-contact")
async def admin_do_not_contact(
    company_id: int, payload: DoNotContact, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    company = await do_not_contact(db, user, company_id, payload.reason)
    return company_out(company)


@admin_router.post("/companies/bulk-reassign")
async def admin_bulk_reassign(
    payload: BulkReassign,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    reassigned = 0
    for company_id in payload.company_ids:
        company = await db.get(Company, company_id)
        if company is None:
            continue
        company.owner_executive_id = payload.executive_id
        reassigned += 1
    from app.modules.audit import service as audit_service

    audit_service.record(
        db, action="empresa_reasignada", entity="company", entity_id="bulk",
        actor_user_id=user.id,
        diff={"executive_id": payload.executive_id, "count": reassigned},
    )
    await db.commit()
    return {"reassigned": reassigned}

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.get("/companies")
async def exec_list_companies(
    db: DbSession,
    user: User = ExecUser,
    seguimiento: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(
        db, scope.companies(user, select(Company)), Company, cursor, limit
    )
    seguimientos = await repository.compute_seguimientos(db, rows)
    items = [company_out(c, seguimientos.get(c.id)) for c in rows]
    if seguimiento is not None:
        if seguimiento not in _SEGUIMIENTO_STAGES:
            raise ProblemError(422, "validation_error", reason="unknown_seguimiento")
        items = [i for i in items if i["seguimiento"] == seguimiento]
    return page_dict(items, next_cursor)


@exec_router.post("/companies", status_code=201)
async def exec_create_company(
    payload: CompanyCreate, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company, matches = await create_company(
        db, user, payload.model_dump(), origin="carga_ejecutivo"
    )
    seguimientos = await repository.compute_seguimientos(db, [company])
    return {
        **company_out(company, seguimientos.get(company.id)),
        "duplicate_candidates": [
            {"company_id": m[0], "score": str(m[1]), **m[2]} for m in matches
        ],
    }


@exec_router.patch("/companies/{company_id}")
async def exec_patch_company(
    company_id: int, payload: CompanyPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company = await patch_company(db, user, company_id, payload.model_dump(exclude_none=True))
    seguimientos = await repository.compute_seguimientos(db, [company])
    return company_out(company, seguimientos.get(company.id))


@exec_router.post("/companies/{company_id}/do-not-contact")
async def exec_do_not_contact(
    company_id: int, payload: DoNotContact, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company = await do_not_contact(db, user, company_id, payload.reason)
    return company_out(company)
