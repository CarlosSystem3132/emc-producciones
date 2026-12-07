"""Plantillas y versiones (`docs/04` §1.4, `AGENTS.md` regla 8): publicar = aprobar.

Las funciones hacen `flush` y no confirman la transacción: el router confirma
después de registrar la auditoría.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.templates.models import Template, TemplateVersion

STATUS_BORRADOR = "borrador"
STATUS_ACTIVA = "activa"
CHANNEL_CORREO_TEXTO = "correo_texto"


def template_out(template: Template) -> dict[str, Any]:
    return {
        "id": template.id,
        "kind": template.kind,
        "name": template.name,
        "channel": template.channel,
        "layout_ref": template.layout_ref,
        "is_default": template.is_default,
        "status": template.status,
        "current_version_id": template.current_version_id,
    }


def version_out(version: TemplateVersion) -> dict[str, Any]:
    return {
        "id": version.id,
        "template_id": version.template_id,
        "version": version.version,
        "subject": version.subject,
        "body": version.body,
        "variables_used": version.variables_used,
        "approved_by": version.approved_by,
    }


async def _template_or_404(db: AsyncSession, template_id: int) -> Template:
    template = await db.get(Template, template_id)
    if template is None:
        raise ProblemError(404, "not_found", entity="template")
    return template


async def _version_or_404(db: AsyncSession, template: Template, version_id: int) -> TemplateVersion:
    version = await db.get(TemplateVersion, version_id)
    if version is None or version.template_id != template.id:
        raise ProblemError(404, "not_found", entity="template_version")
    return version


async def list_templates(db: AsyncSession) -> list[Template]:
    result = await db.execute(select(Template).order_by(Template.kind, Template.id))
    return list(result.scalars().all())


async def get_template(db: AsyncSession, template_id: int) -> Template:
    return await _template_or_404(db, template_id)


async def list_versions(db: AsyncSession, template_id: int) -> list[TemplateVersion]:
    template = await _template_or_404(db, template_id)
    result = await db.execute(
        select(TemplateVersion)
        .where(TemplateVersion.template_id == template.id)
        .order_by(TemplateVersion.version)
    )
    return list(result.scalars().all())


async def create_template(
    db: AsyncSession,
    *,
    kind: str,
    name: str,
    channel: str,
    layout_ref: str | None,
    is_default: bool,
) -> Template:
    template = Template(
        kind=kind,
        name=name,
        channel=channel,
        layout_ref=layout_ref,
        is_default=is_default,
        status=STATUS_BORRADOR,
    )
    db.add(template)
    await db.flush()
    if is_default:
        await _clear_other_defaults(db, kind=kind, keep_id=template.id)
    return template


async def _clear_other_defaults(db: AsyncSession, *, kind: str, keep_id: int) -> None:
    """Solo una plantilla por tipo puede ser la predeterminada."""
    others = await db.execute(
        select(Template).where(
            Template.kind == kind, Template.is_default.is_(True), Template.id != keep_id
        )
    )
    for other in others.scalars().all():
        other.is_default = False


async def create_version(
    db: AsyncSession,
    *,
    template_id: int,
    subject: str | None,
    body: dict[str, Any] | list[Any],
    variables_used: list[str],
    user_id: int,
) -> TemplateVersion:
    template = await _template_or_404(db, template_id)
    last_number = (
        await db.execute(
            select(func.max(TemplateVersion.version)).where(
                TemplateVersion.template_id == template.id
            )
        )
    ).scalar_one()
    version = TemplateVersion(
        template_id=template.id,
        version=(last_number or 0) + 1,
        subject=subject,
        body=body,
        variables_used=variables_used,
        created_by=user_id,
    )
    db.add(version)
    await db.flush()
    return version


async def publish_version(
    db: AsyncSession, *, template_id: int, version_id: int, user_id: int
) -> Template:
    """Publica (aprueba) una versión: queda como vigente y la plantilla pasa a `activa`."""
    template = await _template_or_404(db, template_id)
    version = await _version_or_404(db, template, version_id)
    if template.channel == CHANNEL_CORREO_TEXTO and not (version.subject or "").strip():
        raise ProblemError(422, "template_incomplete", reason="subject_required")

    template.current_version_id = version.id
    template.status = STATUS_ACTIVA
    version.approved_by = user_id
    await db.flush()
    return template
