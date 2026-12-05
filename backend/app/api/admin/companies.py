"""Administración de empresas, importación y duplicados (`docs/04` §6.3)."""

from __future__ import annotations

from datetime import UTC
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from app.api import actions, serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import Company, DuplicateCandidate, Import, ImportRow, User
from app.pagination import page_dict, paginate
from app.repositories import scope
from app.schemas.commercial import (
    BulkReassign,
    CompanyCreate,
    CompanyPatch,
    DoNotContact,
    DuplicateResolve,
    ImportCreate,
    ImportOwner,
)
from app.services import companies as companies_service
from app.services import imports as imports_service

router = APIRouter(prefix="/v1/admin", tags=["admin-empresas"])

AdminUser = Depends(require_roles("admin"))

_SEGUIMIENTO_STAGES = (
    "sin_seguimiento", "invitada", "nuevo", "contactado", "interesado",
    "propuesta_enviada", "negociacion", "reservado", "vendido", "descartado",
)


@router.get("/companies")
async def list_companies(
    db: DbSession,
    user: User = AdminUser,
    seguimiento: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(
        db, scope.companies(user, select(Company)), Company, cursor, limit
    )
    seguimientos = await companies_service.compute_seguimientos(db, rows)
    items = [serializers.company_out(c, seguimientos.get(c.id)) for c in rows]
    if seguimiento is not None:
        if seguimiento not in _SEGUIMIENTO_STAGES:
            raise ProblemError(422, "validation_error", reason="unknown_seguimiento")
        items = [i for i in items if i["seguimiento"] == seguimiento]
    return page_dict(items, next_cursor)


@router.post("/companies", status_code=201)
async def create_company(
    payload: CompanyCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    company, matches = await actions.create_company(
        db, user, payload.model_dump(), origin="carga_admin"
    )
    seguimientos = await companies_service.compute_seguimientos(db, [company])
    return {
        **serializers.company_out(company, seguimientos.get(company.id)),
        "duplicate_candidates": [
            {"company_id": m[0], "score": str(m[1]), **m[2]} for m in matches
        ],
    }


@router.patch("/companies/{company_id}")
async def patch_company(
    company_id: int, payload: CompanyPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    company = await actions.patch_company(db, user, company_id, payload.model_dump(exclude_none=True))
    seguimientos = await companies_service.compute_seguimientos(db, [company])
    return serializers.company_out(company, seguimientos.get(company.id))


@router.post("/companies/{company_id}/do-not-contact")
async def do_not_contact(
    company_id: int, payload: DoNotContact, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    company = await actions.do_not_contact(db, user, company_id, payload.reason)
    return serializers.company_out(company)


@router.post("/companies/bulk-reassign")
async def bulk_reassign(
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
    from app.services import audit as audit_service

    audit_service.record(
        db, action="empresa_reasignada", entity="company", entity_id="bulk",
        actor_user_id=user.id,
        diff={"executive_id": payload.executive_id, "count": reassigned},
    )
    await db.commit()
    return {"reassigned": reassigned}


@router.post("/imports", status_code=201)
async def create_import(
    payload: ImportCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    import_row = await imports_service.preview_import(
        db, user_id=user.id, filename=payload.filename, rows=payload.rows,
        origin="carga_admin",
    )
    rows = (
        await db.execute(
            select(ImportRow).where(ImportRow.import_id == import_row.id)
            .order_by(ImportRow.row_number)
        )
    ).scalars()
    return {
        **serializers.import_out(import_row),
        "rows": [
            {"row_number": r.row_number, "result": r.result, "detail": r.detail} for r in rows
        ],
    }


@router.get("/imports/template")
async def import_template(user: User = AdminUser) -> Response:
    return Response(content=imports_service.template_csv(), media_type="text/csv")


@router.get("/imports/{import_id}")
async def get_import(
    import_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    rows = (
        await db.execute(
            select(ImportRow).where(ImportRow.import_id == import_id).order_by(ImportRow.row_number)
        )
    ).scalars()
    return {
        **serializers.import_out(import_row),
        "rows": [
            {"row_number": r.row_number, "result": r.result, "detail": r.detail} for r in rows
        ],
    }


@router.post("/imports/{import_id}/confirm")
async def confirm_import(
    import_id: int, payload: ImportOwner, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    created = await imports_service.confirm_import(
        db, import_row, actor_user_id=user.id, is_admin=True,
        owner_executive_id=payload.owner_executive_id,
    )
    return {"created": len(created), "company_ids": created}


@router.get("/duplicates")
async def list_duplicates(
    db: DbSession,
    user: User = AdminUser,
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = select(DuplicateCandidate)
    if status is not None:
        stmt = stmt.where(DuplicateCandidate.status == status)
    rows, next_cursor = await paginate(db, stmt, DuplicateCandidate, cursor, limit)
    return page_dict([serializers.duplicate_out(d) for d in rows], next_cursor)


@router.post("/duplicates/{candidate_id}/resolve")
async def resolve_duplicate(
    candidate_id: int, payload: DuplicateResolve, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    candidate = await db.get(DuplicateCandidate, candidate_id)
    if candidate is None:
        raise ProblemError(404, "not_found", entity="duplicate")
    if candidate.status != "pendiente":
        raise ProblemError(409, "already_processed")

    action = payload.action
    if action == "revision":
        return serializers.duplicate_out(candidate)

    if action == "fusionar":
        await _merge_companies(db, candidate.company_a, candidate.company_b, user.id)
        candidate.status = "fusionado"
    elif action == "vincular":
        candidate.status = "vinculado"
    else:
        candidate.status = "distinto"

    candidate.resolved_by = user.id
    from datetime import datetime

    candidate.resolved_at = datetime.now(UTC)
    from app.services import audit as audit_service

    audit_service.record(
        db, action="duplicado_resuelto", entity="duplicate_candidate", entity_id=candidate.id,
        actor_user_id=user.id, diff={"action": action, "reason": payload.reason},
    )
    await db.commit()
    return serializers.duplicate_out(candidate)


async def _merge_companies(db: DbSession, company_a: int, company_b: int, actor_id: int) -> None:
    """Fusión: mueve contactos, oportunidades y actividades a la empresa A.

    La empresa B queda `descartada` (nunca se borra, para conservar la auditoría).
    """
    from app.models import Activity, Contact, Lead

    keep = await db.get(Company, company_a)
    merged = await db.get(Company, company_b)
    if keep is None or merged is None:
        raise ProblemError(404, "not_found", entity="company")

    for contact in (await db.execute(select(Contact).where(Contact.company_id == company_b))).scalars():
        contact.company_id = company_a
    for lead in (await db.execute(select(Lead).where(Lead.company_id == company_b))).scalars():
        lead.company_id = company_a
    for activity in (
        await db.execute(select(Activity).where(Activity.company_id == company_b))
    ).scalars():
        activity.company_id = company_a

    merged.status = "descartada"
    if keep.owner_executive_id is None:
        keep.owner_executive_id = merged.owner_executive_id
