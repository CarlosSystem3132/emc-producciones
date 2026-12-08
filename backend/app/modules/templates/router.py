"""Rutas HTTP de plantillas para el administrador (`docs/04` §6.3, `docs/03` §3.6)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response

from app.core.deps import DbSession, require_roles
from app.modules.audit import service as audit_service
from app.modules.templates import service as templates_service
from app.modules.templates.schemas import (
    TemplateCreate,
    TemplatePatch,
    TemplatePreview,
    TemplatePublish,
    TemplateRestore,
    TemplateVersionCreate,
)
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin/templates", tags=["admin-plantillas"])

AdminUser = Depends(require_roles("admin"))


@admin_router.get("")
async def list_templates(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    templates = await templates_service.list_templates(db)
    return {"items": [templates_service.template_out(t) for t in templates]}


@admin_router.get("/variables")
async def template_variables(user: User = AdminUser) -> dict[str, Any]:
    """Variables de «Insertar variable» (`docs/03` §3.6, `docs/07` §5)."""
    return {"items": templates_service.allowed_variables()}


@admin_router.patch("/{template_id}")
async def patch_template(
    template_id: int,
    payload: TemplatePatch,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    """Edita la plantilla (`docs/03` §3.6: nombre)."""
    template = await templates_service.get_template(db, template_id)
    if payload.name is not None:
        template.name = payload.name
    audit_service.record(
        db, action="plantilla_editada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id, diff={"name": template.name},
    )
    await db.commit()
    return templates_service.template_out(template)


@admin_router.post("", status_code=201)
async def create_template(
    payload: TemplateCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    template = await templates_service.create_template(
        db,
        kind=payload.kind,
        name=payload.name,
        channel=payload.channel,
        layout_ref=payload.layout_ref,
        is_default=payload.is_default,
        user_id=user.id,
    )
    audit_service.record(
        db, action="plantilla_creada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id, diff={"kind": template.kind, "channel": template.channel},
    )
    if template.channel == "pdf" and template.kind in {"invitacion", "invitacion_comercial"}:
        initial_versions = await templates_service.list_versions(db, template.id)
        audit_service.record(
            db,
            action="plantilla_version_creada",
            entity="template",
            entity_id=str(template.id),
            actor_user_id=user.id,
            diff={"version_id": initial_versions[0].id, "version": initial_versions[0].version},
        )
    await db.commit()
    return templates_service.template_out(template)


@admin_router.get("/{template_id}/versions")
async def list_versions(template_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    versions = await templates_service.list_versions(db, template_id)
    return {"items": [templates_service.version_out(v) for v in versions]}


@admin_router.post("/{template_id}/versions", status_code=201)
async def create_version(
    template_id: int,
    payload: TemplateVersionCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    version = await templates_service.create_version(
        db,
        template_id=template_id,
        subject=payload.subject,
        body=payload.body,
        variables_used=payload.variables_used,
        user_id=user.id,
    )
    audit_service.record(
        db, action="plantilla_version_creada", entity="template", entity_id=str(template_id),
        actor_user_id=user.id, diff={"version": version.version},
    )
    await db.commit()
    return templates_service.version_out(version)


@admin_router.post("/{template_id}/publish")
async def publish_template(
    template_id: int,
    payload: TemplatePublish,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    template = await templates_service.publish_version(
        db, template_id=template_id, version_id=payload.version_id, user_id=user.id
    )
    audit_service.record(
        db, action="plantilla_publicada", entity="template", entity_id=str(template_id),
        actor_user_id=user.id, diff={"version_id": payload.version_id},
    )
    await db.commit()
    return templates_service.template_out(template)


@admin_router.post("/{template_id}/preview")
async def preview_template(
    template_id: int,
    payload: TemplatePreview,
    db: DbSession,
    user: User = AdminUser,
) -> Response:
    """Vista previa con datos de ejemplo (`docs/03` §3.6)."""
    media_type, content = await templates_service.preview(
        db, template_id=template_id, version_id=payload.version_id
    )
    return Response(content=content, media_type=media_type)


@admin_router.post("/{template_id}/duplicate", status_code=201)
async def duplicate_template(
    template_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Duplicar» (`docs/03` §3.6): copia como borrador con su última versión."""
    clone = await templates_service.duplicate_template(
        db, template_id=template_id, user_id=user.id
    )
    audit_service.record(
        db, action="plantilla_duplicada", entity="template", entity_id=str(clone.id),
        actor_user_id=user.id, diff={"source_id": template_id},
    )
    await db.commit()
    return templates_service.template_out(clone)


@admin_router.post("/{template_id}/archive")
async def archive_template(
    template_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Archivar» (`docs/03` §3.6): se retira sin eliminarla."""
    template = await templates_service.archive_template(db, template_id=template_id)
    audit_service.record(
        db, action="plantilla_archivada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id,
    )
    await db.commit()
    return templates_service.template_out(template)


@admin_router.post("/{template_id}/restore-version")
async def restore_template_version(
    template_id: int,
    payload: TemplateRestore,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    """«Restaurar versión» (`docs/03` §3.6): vuelve a ser la vigente."""
    template = await templates_service.restore_version(
        db, template_id=template_id, version_id=payload.version_id
    )
    audit_service.record(
        db, action="plantilla_version_restaurada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id, diff={"version_id": payload.version_id},
    )
    await db.commit()
    return templates_service.template_out(template)


@admin_router.post("/{template_id}/default")
async def set_default_template(
    template_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Marcar como predeterminada» (`docs/03` §3.6)."""
    template = await templates_service.set_default(db, template_id=template_id)
    audit_service.record(
        db, action="plantilla_predeterminada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id,
    )
    await db.commit()
    return templates_service.template_out(template)


# ------------------------------------------------------------------ ejecutivo

exec_router = APIRouter(prefix="/v1/exec/templates", tags=["exec-plantillas"])

ExecUser = Depends(require_roles("admin", "ejecutivo"))


@exec_router.get("")
async def exec_list_templates(db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    """Solo plantillas **publicadas** (`docs/04` §6.4): publicar = aprobar."""
    templates = await templates_service.list_published(db)
    return {
        "items": [
            templates_service.template_out(t, await templates_service.current_version(db, t))
            for t in templates
        ]
    }


@exec_router.post("/{template_id}/preview")
async def exec_preview_template(
    template_id: int,
    payload: TemplatePreview,
    db: DbSession,
    user: User = ExecUser,
) -> Response:
    media_type, content = await templates_service.preview(
        db, template_id=template_id, version_id=payload.version_id
    )
    return Response(content=content, media_type=media_type)
