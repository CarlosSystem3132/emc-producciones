"""Cartera del ejecutivo: empresas e importación (`docs/04` §6.4).

Solo datos propios: el filtro lo aplica `app/repositories/scope.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api import actions, serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import Company, Import, ImportRow, User
from app.pagination import page_dict, paginate
from app.repositories import scope
from app.schemas.commercial import (
    CompanyCreate,
    CompanyPatch,
    DoNotContact,
    ImportCreate,
    ImportOwner,
)
from app.services import companies as companies_service
from app.services import imports as imports_service

router = APIRouter(prefix="/v1/exec", tags=["exec-empresas"])

ExecUser = Depends(require_roles("ejecutivo", "admin"))

_SEGUIMIENTO_STAGES = (
    "sin_seguimiento", "invitada", "nuevo", "contactado", "interesado",
    "propuesta_enviada", "negociacion", "reservado", "vendido", "descartado",
)


@router.get("/companies")
async def list_companies(
    db: DbSession,
    user: User = ExecUser,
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
    payload: CompanyCreate, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company, matches = await actions.create_company(
        db, user, payload.model_dump(), origin="carga_ejecutivo"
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
    company_id: int, payload: CompanyPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company = await actions.patch_company(db, user, company_id, payload.model_dump(exclude_none=True))
    seguimientos = await companies_service.compute_seguimientos(db, [company])
    return serializers.company_out(company, seguimientos.get(company.id))


@router.post("/companies/{company_id}/do-not-contact")
async def do_not_contact(
    company_id: int, payload: DoNotContact, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    company = await actions.do_not_contact(db, user, company_id, payload.reason)
    return serializers.company_out(company)


@router.post("/imports", status_code=201)
async def create_import(payload: ImportCreate, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    """La importación del ejecutivo queda en su cartera (`docs/03` §3.2)."""
    import_row = await imports_service.preview_import(
        db, user_id=user.id, filename=payload.filename, rows=payload.rows,
        origin="carga_ejecutivo",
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


@router.post("/imports/{import_id}/confirm")
async def confirm_import(
    import_id: int, payload: ImportOwner, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    if import_row.user_id != user.id:
        raise ProblemError(404, "not_found", entity="import")
    created = await imports_service.confirm_import(
        db, import_row, actor_user_id=user.id, is_admin=False,
        owner_executive_id=user.id,
    )
    return {"created": len(created), "company_ids": created}
