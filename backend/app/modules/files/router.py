"""Rutas HTTP de archivos adjuntos (`docs/08`): comprobantes, contratos, foto y logo.

Subida validada por la API (tipo, tamaño y propósito) y URL firmada de lectura.
Sin almacenamiento configurado responde `storage_not_configured` (503) y el
panel conserva la referencia en texto (`docs/03` §3.5.1).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.modules.files import service as files_service
from app.modules.leads.models import Lead
from app.modules.reservations.models import Reservation
from app.modules.users.models import ExecutiveProfile, User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-archivos"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-archivos"])

AdminUser = Depends(require_roles("admin"))
ExecUser = Depends(require_roles("ejecutivo", "admin"))


async def _upload(
    user: User, purpose: str, file: UploadFile
) -> dict[str, Any]:
    if purpose == "logo" and user.role != "admin":
        raise ProblemError(403, "forbidden_role")
    data = await file.read(files_service.MAX_UPLOAD_BYTES + 1)
    return files_service.upload(purpose, file.filename or "archivo", data)


async def _file_url(db: AsyncSession, user: User, key: str) -> dict[str, str]:
    """Firma solo archivos propios del ejecutivo; el administrador puede leerlos todos."""
    files_service.validate_key(key)
    if user.role != "admin":
        prefix = key.split("/", 1)[0]
        if prefix == "avatar":
            owned = await db.scalar(
                select(ExecutiveProfile.user_id).where(
                    ExecutiveProfile.user_id == user.id,
                    ExecutiveProfile.avatar_key == key,
                )
            )
        elif prefix in ("comprobante", "contrato"):
            field = Reservation.proof_key if prefix == "comprobante" else Reservation.contract_key
            owned = await db.scalar(
                select(Reservation.id)
                .join(Lead, Lead.id == Reservation.lead_id)
                .where(Reservation.executive_id == user.id, field == key)
            )
        else:
            owned = None
        if owned is None:
            raise ProblemError(404, "not_found", entity="file")
    return {"url": files_service.presigned_url(key)}


@exec_router.post("/files")
async def exec_upload_file(
    purpose: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    user: User = ExecUser,
) -> dict[str, Any]:
    """Sube un comprobante, contrato o foto; devuelve `key` y URL firmada."""
    return await _upload(user, purpose, file)


@admin_router.post("/files")
async def admin_upload_file(
    purpose: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    user: User = AdminUser,
) -> dict[str, Any]:
    """Lo mismo que el ejecutivo, más el logo de «Tema y marca» (§3.6)."""
    return await _upload(user, purpose, file)


@exec_router.get("/files/url")
async def exec_file_url(
    key: Annotated[str, Query()], db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    return await _file_url(db, user, key)


@admin_router.get("/files/url")
async def admin_file_url(
    key: Annotated[str, Query()], db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    return await _file_url(db, user, key)
