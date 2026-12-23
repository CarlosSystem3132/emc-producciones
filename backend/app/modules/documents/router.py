"""Rutas HTTP de documentos (`docs/04` §6.3 y §6.4, `docs/03` §3.7).

El asistente «Nuevo documento» vive en `service.create_from_template`; aquí solo se
valida la entrada, se registra la auditoría y se confirma la transacción.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, get_current_user, require_roles
from app.core.pagination import page_dict, paginate
from app.modules.audit import service as audit_service
from app.modules.documents import service as documents_service
from app.modules.documents.models import Document
from app.modules.documents.schemas import DocumentCreate
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-documentos"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-documentos"])


def _create_kwargs(payload: DocumentCreate) -> dict[str, Any]:
    return {
        "template_id": payload.template_id,
        "company_id": payload.company_id,
        "contact_id": payload.contact_id,
        "lead_id": payload.lead_id,
        "lines": [line.model_dump() for line in payload.lines],
        "edited_blocks": [block.model_dump() for block in payload.edited_blocks],
    }


async def _list_documents(
    db: DbSession,
    user: User,
    kind: str | None,
    status_filter: str | None,
    cursor: int | None,
    limit: int | None,
    company_id: int | None = None,
    created_by: int | None = None,
) -> dict[str, Any]:
    stmt = scope.documents(user, select(Document))
    if kind is not None:
        stmt = stmt.where(Document.kind == kind)
    if status_filter is not None:
        stmt = stmt.where(Document.status == status_filter)
    # Pestaña «Documentos» de la empresa y filtro por ejecutivo (`docs/03` §3.2 y §3.7).
    if company_id is not None:
        stmt = stmt.where(Document.company_id == company_id)
    if created_by is not None:
        stmt = stmt.where(Document.created_by == created_by)
    rows, next_cursor = await paginate(db, stmt, Document, cursor, limit)
    return page_dict([documents_service.document_out(row) for row in rows], next_cursor)


async def _create_document(db: DbSession, user: User, payload: DocumentCreate) -> dict[str, Any]:
    document = await documents_service.create_from_template(db, user=user, **_create_kwargs(payload))
    audit_service.record(
        db,
        action="documento_generado",
        entity="document",
        entity_id=document.id,
        actor_user_id=user.id,
        diff={"kind": document.kind, "code": document.code, "company_id": document.company_id},
    )
    await db.commit()
    return documents_service.document_out(document)


async def _send_document(db: DbSession, user: User, document_id: int) -> dict[str, Any]:
    result = await documents_service.send_document(db, user=user, document_id=document_id)
    await db.commit()
    return result


async def _download_document(db: DbSession, user: User, document_id: int) -> Response:
    await documents_service.get_document_for(db, user, document_id)
    payload = await documents_service.render_pdf(db, document_id)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="documento-{document_id}.pdf"'},
    )


# ------------------------------------------------------------- ambas superficies
# Un único handler por ruta registrado en los dos routers; el rol se exige en el
# decorador de cada superficie (`docs/04` §5: rol por ruta).


@exec_router.get("/documents", dependencies=[Depends(require_roles("admin", "ejecutivo"))])
@admin_router.get("/documents", dependencies=[Depends(require_roles("admin"))])
async def list_documents(
    db: DbSession,
    user: User = Depends(get_current_user),
    kind: str | None = Query(None),
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
    company_id: int | None = Query(None),
    created_by: int | None = Query(None),
) -> dict[str, Any]:
    return await _list_documents(
        db, user, kind, status, cursor, limit, company_id=company_id, created_by=created_by
    )


@exec_router.post("/documents", status_code=201, dependencies=[Depends(require_roles("admin", "ejecutivo"))])
@admin_router.post("/documents", status_code=201, dependencies=[Depends(require_roles("admin"))])
async def create_document(
    payload: DocumentCreate, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await _create_document(db, user, payload)


@exec_router.post(
    "/documents/{document_id}/send",
    dependencies=[Depends(require_roles("admin", "ejecutivo"))],
)
@admin_router.post("/documents/{document_id}/send", dependencies=[Depends(require_roles("admin"))])
async def send_document(
    document_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await _send_document(db, user, document_id)


@exec_router.get(
    "/documents/{document_id}/download",
    dependencies=[Depends(require_roles("admin", "ejecutivo"))],
)
@admin_router.get("/documents/{document_id}/download", dependencies=[Depends(require_roles("admin"))])
async def download_document(
    document_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> Response:
    return await _download_document(db, user, document_id)


# --------------------------------------------------------------- administrador


@admin_router.post("/documents/{document_id}/void", dependencies=[Depends(require_roles("admin"))])
async def admin_void_document(
    document_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    document = await documents_service.void_document(db, user=user, document_id=document_id)
    audit_service.record(
        db,
        action="documento_anulado",
        entity="document",
        entity_id=document.id,
        actor_user_id=user.id,
        diff={"code": document.code},
    )
    await db.commit()
    return documents_service.document_out(document)
