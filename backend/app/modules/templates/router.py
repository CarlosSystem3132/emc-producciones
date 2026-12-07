"""Rutas HTTP de plantillas para el administrador (`docs/04` §6.3, `docs/03` §3.6)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.deps import DbSession, require_roles
from app.modules.audit import service as audit_service
from app.modules.templates import service as templates_service
from app.modules.templates.schemas import TemplateCreate, TemplatePublish, TemplateVersionCreate
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin/templates", tags=["admin-plantillas"])

AdminUser = Depends(require_roles("admin"))


@admin_router.get("")
async def list_templates(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    templates = await templates_service.list_templates(db)
    return {"items": [templates_service.template_out(t) for t in templates]}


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
    )
    audit_service.record(
        db, action="plantilla_creada", entity="template", entity_id=str(template.id),
        actor_user_id=user.id, diff={"kind": template.kind, "channel": template.channel},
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
