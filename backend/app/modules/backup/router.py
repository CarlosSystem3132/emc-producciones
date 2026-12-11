"""Descarga manual del respaldo de datos comerciales (`docs/03` §3.12 y §4.5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.core.deps import DbSession, get_current_user, require_roles
from app.modules.audit import service as audit_service
from app.modules.backup import service as backup_service
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin/backup", tags=["admin-respaldo"])
exec_router = APIRouter(prefix="/v1/exec/backup", tags=["exec-respaldo"])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@exec_router.get("", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.get("", dependencies=[Depends(require_roles("admin"))])
async def download_backup(db: DbSession, user: User = Depends(get_current_user)) -> Response:
    """Libro de Excel con empresas, contactos, oportunidades, reservas y ventas.

    El ejecutivo solo descarga su cartera (`core/scope.py`); el administrador
    descarga todo. Es el respaldo manual que sustituye a la automatización
    omitida (`docs/09` §17). La descarga queda auditada (`docs/04` §8).
    """
    payload = await backup_service.build_backup(db, user)
    audit_service.record(
        db,
        action="respaldo_descargado",
        entity="backup",
        entity_id="manual",
        actor_user_id=user.id,
        diff={"alcance": "completo" if user.role == "admin" else "cartera"},
    )
    await db.commit()
    return Response(
        content=payload,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{backup_service.filename(user)}"'},
    )
