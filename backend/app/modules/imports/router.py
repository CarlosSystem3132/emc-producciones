"""Rutas HTTP del módulo `imports` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import select

from app.core.deps import DbSession, get_current_user, require_roles
from app.core.errors import ProblemError
from app.modules.imports import service as imports_service
from app.modules.imports.models import Import, ImportRow
from app.modules.imports.schemas import ImportCreate, ImportOwner, import_out
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-importacion"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-importacion"])


AdminUser = Depends(require_roles("admin"))

_SEGUIMIENTO_STAGES = (
    "sin_seguimiento", "invitada", "nuevo", "contactado", "interesado",
    "propuesta_enviada", "negociacion", "reservado", "vendido", "descartado",
)


async def _import_payload(db: DbSession, import_row: Import) -> dict[str, Any]:
    """Ficha de la importación con el resultado de cada fila (`docs/03` §3.2)."""
    rows = (
        await db.execute(
            select(ImportRow).where(ImportRow.import_id == import_row.id)
            .order_by(ImportRow.row_number)
        )
    ).scalars()
    return {
        **import_out(import_row),
        "rows": [
            {"row_number": r.row_number, "result": r.result, "detail": r.detail} for r in rows
        ],
    }


async def _create_import(
    db: DbSession, user: User, payload: ImportCreate, *, origin: str
) -> dict[str, Any]:
    import_row = await imports_service.preview_import(
        db, user_id=user.id, filename=payload.filename, rows=payload.rows,
        origin=origin,
    )
    return await _import_payload(db, import_row)


async def _confirm_import(
    db: DbSession,
    user: User,
    import_id: int,
    payload: ImportOwner,
    *,
    is_admin: bool,
    owner_executive_id: int | None,
) -> dict[str, Any]:
    """Confirma la importación; el ejecutivo solo confirma las suyas."""
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    if not is_admin and import_row.user_id != user.id:
        raise ProblemError(404, "not_found", entity="import")
    created = await imports_service.confirm_import(
        db, import_row, actor_user_id=user.id, is_admin=is_admin,
        owner_executive_id=owner_executive_id,
    )
    return {"created": len(created), "company_ids": created}


@admin_router.post("/imports", status_code=201)
async def admin_create_import(
    payload: ImportCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    return await _create_import(db, user, payload, origin="carga_admin")


@admin_router.get("/imports/template")
async def admin_import_template(user: User = AdminUser) -> Response:
    return Response(content=imports_service.template_csv(), media_type="text/csv")


@exec_router.post("/imports/parse")
@admin_router.post("/imports/parse")
async def parse_import_file(
    file: Annotated[UploadFile, File()],
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Extrae encabezados y filas de un `.csv` (`docs/03` §3.2).

    La carga es solo CSV contra la plantilla fija. El panel muestra el paso de
    «mapeo de columnas» con estos encabezados y luego llama a `POST /imports`
    con las filas ya mapeadas.
    """
    data = await file.read(imports_service.MAX_IMPORT_BYTES + 1)
    headers, rows = imports_service.parse_upload(file.filename or "", data)
    return {"filename": file.filename, "headers": headers, "rows": rows}


@admin_router.get("/imports/{import_id}")
async def admin_get_import(
    import_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    return await _import_payload(db, import_row)


@admin_router.post("/imports/{import_id}/confirm")
async def admin_confirm_import(
    import_id: int, payload: ImportOwner, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _confirm_import(
        db, user, import_id, payload, is_admin=True,
        owner_executive_id=payload.owner_executive_id,
    )

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.post("/imports", status_code=201)
async def exec_create_import(payload: ImportCreate, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    """La importación del ejecutivo queda en su cartera (`docs/03` §3.2)."""
    return await _create_import(db, user, payload, origin="carga_ejecutivo")


@exec_router.post("/imports/{import_id}/confirm")
async def exec_confirm_import(
    import_id: int, payload: ImportOwner, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    return await _confirm_import(
        db, user, import_id, payload, is_admin=False, owner_executive_id=user.id,
    )
