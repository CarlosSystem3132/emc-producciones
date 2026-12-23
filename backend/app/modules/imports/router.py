"""Rutas HTTP del módulo `imports` (`docs/04` §6.3 y §6.4).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
La importación del ejecutivo se **presenta** a aprobación (`/submit`): ninguna
fila se incorpora a una cartera ni recibe invitación antes de que el
administrador la apruebe (`docs/12` DEC-05).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, get_current_user, require_roles
from app.core.errors import ProblemError
from app.modules.imports import service as imports_service
from app.modules.imports.models import STATUS_PENDIENTE_APROBACION, Import, ImportRow
from app.modules.imports.schemas import (
    BatchDecision,
    ImportConfirm,
    ImportCreate,
    RowDecision,
    import_out,
    row_out,
)
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-importacion"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-importacion"])

AdminUser = Depends(require_roles("admin"))
ExecUser = Depends(require_roles("ejecutivo", "admin"))


async def _import_payload(db: AsyncSession, import_row: Import) -> dict[str, Any]:
    """Ficha de la importación con el resultado de cada fila (`docs/03` §3.2)."""
    rows = (
        await db.execute(
            select(ImportRow).where(ImportRow.import_id == import_row.id)
            .order_by(ImportRow.row_number)
        )
    ).scalars()
    return {**import_out(import_row), "rows": [row_out(r) for r in rows]}


async def _create_import(db: AsyncSession, user: User, payload: ImportCreate) -> dict[str, Any]:
    import_row = await imports_service.preview_import(
        db, user_id=user.id, filename=payload.filename, rows=payload.rows,
    )
    return await _import_payload(db, import_row)


async def _get_import(db: AsyncSession, import_id: int, user: User, *, is_admin: bool) -> Import:
    import_row = await db.get(Import, import_id)
    if import_row is None:
        raise ProblemError(404, "not_found", entity="import")
    if not is_admin and import_row.user_id != user.id:
        raise ProblemError(404, "not_found", entity="import")
    return import_row


def _decision(row_id: int, action: str, reason: str | None) -> dict[str, Any]:
    return {"row_id": row_id, "action": action, "reason": reason}


async def _review(
    db: AsyncSession,
    user: User,
    import_id: int,
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    import_row = await _get_import(db, import_id, user, is_admin=True)
    outcome = await imports_service.review_rows(
        db, import_row, actor_user_id=user.id, decisions=decisions
    )
    return {"import": await _import_payload(db, import_row), **outcome}


# ---------------------------------------------------------------------------
# Administrador
# ---------------------------------------------------------------------------


@admin_router.post("/imports", status_code=201)
async def admin_create_import(
    payload: ImportCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _create_import(db, user, payload)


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


@admin_router.get("/imports/pending")
async def admin_pending_imports(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    """Importaciones que esperan aprobación administrativa (`docs/03` §3.2.1)."""
    imports = (
        (
            await db.execute(
                select(Import)
                .where(Import.status == STATUS_PENDIENTE_APROBACION)
                .order_by(Import.id.desc())
            )
        )
        .scalars()
        .all()
    )
    authors = {
        author.id: author
        for author in (
            await db.execute(
                select(User).where(User.id.in_([item.user_id for item in imports if item.user_id]))
            )
        ).scalars()
    }

    def submitted_by(item: Import) -> dict[str, Any] | None:
        author = authors.get(item.user_id) if item.user_id else None
        return {
            "id": item.submitted_by_exec_id,
            "email": getattr(author, "email", None),
            "full_name": getattr(author, "full_name", None),
        }

    return {
        "items": [
            {
                **import_out(item),
                "submitted_by": submitted_by(item) if item.submitted_by_exec_id else None,
            }
            for item in imports
        ]
    }


@admin_router.get("/imports/{import_id}")
async def admin_get_import(
    import_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _import_payload(db, await _get_import(db, import_id, user, is_admin=True))


@admin_router.post("/imports/{import_id}/confirm")
async def admin_confirm_import(
    import_id: int, payload: ImportConfirm, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """Confirma una carga administrativa con su modo de asignación (AF-08)."""
    import_row = await _get_import(db, import_id, user, is_admin=True)
    outcome = await imports_service.confirm_import(
        db, import_row, actor_user_id=user.id,
        assignment_mode=payload.assignment_mode,
        owner_executive_id=payload.owner_executive_id,
    )
    return {"import": await _import_payload(db, import_row), **outcome}


@admin_router.post("/imports/{import_id}/rows/{row_id}/approve")
async def admin_approve_row(
    import_id: int, row_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _review(db, user, import_id, [_decision(row_id, "aprobar", None)])


@admin_router.post("/imports/{import_id}/rows/{row_id}/reject")
async def admin_reject_row(
    import_id: int, row_id: int, payload: RowDecision, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _review(db, user, import_id, [_decision(row_id, "rechazar", payload.reason)])


@admin_router.post("/imports/{import_id}/approve-batch")
async def admin_approve_batch(
    import_id: int, payload: BatchDecision, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _review(
        db, user, import_id, [_decision(row_id, "aprobar", None) for row_id in payload.row_ids]
    )


@admin_router.post("/imports/{import_id}/reject-batch")
async def admin_reject_batch(
    import_id: int, payload: BatchDecision, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _review(
        db, user, import_id,
        [_decision(row_id, "rechazar", payload.reason) for row_id in payload.row_ids],
    )


# ---------------------------------------------------------------------------
# Ejecutivo
# ---------------------------------------------------------------------------


@exec_router.post("/imports", status_code=201)
async def exec_create_import(
    payload: ImportCreate, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Previsualiza la carga del ejecutivo; no crea cartera ni envía correo."""
    return await _create_import(db, user, payload)


@exec_router.get("/imports")
async def exec_list_imports(db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    """«Mis importaciones» (`docs/03` §4.2): estado y filas del ejecutivo."""
    rows = (
        await db.execute(
            select(Import).where(Import.user_id == user.id).order_by(Import.id.desc()).limit(50)
        )
    ).scalars().all()
    return {"items": [import_out(row) for row in rows]}


@exec_router.get("/imports/{import_id}")
async def exec_get_import(
    import_id: int, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    return await _import_payload(db, await _get_import(db, import_id, user, is_admin=False))


@exec_router.post("/imports/{import_id}/submit")
async def exec_submit_import(
    import_id: int, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Presenta la importación a aprobación administrativa (`docs/04` §6.4)."""
    import_row = await _get_import(db, import_id, user, is_admin=False)
    await imports_service.submit_import(db, import_row, actor_user_id=user.id)
    return await _import_payload(db, import_row)
