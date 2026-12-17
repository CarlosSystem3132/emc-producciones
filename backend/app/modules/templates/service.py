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
STATUS_ARCHIVADA = "archivada"
CHANNEL_CORREO_TEXTO = "correo_texto"


def template_out(template: Template, version: TemplateVersion | None = None) -> dict[str, Any]:
    data = {
        "id": template.id,
        "kind": template.kind,
        "name": template.name,
        "channel": template.channel,
        "layout_ref": template.layout_ref,
        "is_default": template.is_default,
        "status": template.status,
        "current_version_id": template.current_version_id,
    }
    if version is not None:
        data["current_version"] = version_out(version)
    return data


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


async def list_published(db: AsyncSession) -> list[Template]:
    """Plantillas publicadas (`activa` con versión vigente): las únicas que usan los ejecutivos."""
    result = await db.execute(
        select(Template)
        .where(Template.status == STATUS_ACTIVA, Template.current_version_id.is_not(None))
        .order_by(Template.kind, Template.id)
    )
    return list(result.scalars().all())


async def current_version(db: AsyncSession, template: Template) -> TemplateVersion | None:
    if template.current_version_id is None:
        return None
    return await db.get(TemplateVersion, template.current_version_id)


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
    user_id: int | None = None,
) -> Template:
    if channel == "pdf":
        layout_ref = "invitacion" if kind in {"invitacion", "invitacion_comercial"} else "membrete"
    else:
        layout_ref = None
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
    if channel == "pdf" and kind in {"invitacion", "invitacion_comercial"}:
        from app.modules.documents.service import INVITACION_DEFAULT_BLOCKS

        db.add(
            TemplateVersion(
                template_id=template.id,
                version=1,
                body=INVITACION_DEFAULT_BLOCKS,
                variables_used=[],
                created_by=user_id,
            )
        )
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
    body: dict[str, Any] | list[Any] | str,
    variables_used: list[str],
    user_id: int,
) -> TemplateVersion:
    """Nueva versión como borrador; el cuerpo pasa el validador de bloques (`docs/07` §6)."""
    from app.modules.documents import templating

    template = await _template_or_404(db, template_id)
    detected = _validate_body(template, body)
    last_number = (
        await db.execute(
            select(func.max(TemplateVersion.version)).where(
                TemplateVersion.template_id == template.id
            )
        )
    ).scalar_one()
    if template.channel == CHANNEL_CORREO_TEXTO:
        normalized_body = templating.normalize_plain_text(body)
        if normalized_body is None:
            raise ProblemError(422, "block_unknown")
        body = normalized_body
        detected = _validate_body(template, body)
    version = TemplateVersion(
        template_id=template.id,
        version=(last_number or 0) + 1,
        subject=subject,
        body=body,
        variables_used=variables_used or detected,
        created_by=user_id,
    )
    db.add(version)
    await db.flush()
    return version


def _validate_body(template: Template, body: Any) -> list[str]:
    """Valida el cuerpo con las reglas de `docs/07` §6 y devuelve las variables usadas.

    Bloque desconocido → `block_unknown`; variable fuera de la lista blanca o
    sintaxis `{% %}` → `variable_not_allowed` / `template_syntax`.
    """
    from app.modules.documents import templating

    texts: list[str] = []
    if template.channel == CHANNEL_CORREO_TEXTO:
        text = templating.normalize_plain_text(body)
        if text is None:
            raise ProblemError(422, "block_unknown")
        texts.append(text)
    elif isinstance(body, str):
        texts.append(body)
    else:
        blocks = templating.normalize_blocks(body)
        texts.extend(block["contenido"] for block in blocks)
    used: dict[str, None] = {}
    for text in texts:
        templating.validate_text(text)
        for name in templating.used_variables(text):
            used.setdefault(name, None)
    return list(used)


def allowed_variables() -> list[str]:
    """Variables de «Insertar variable» (`docs/07` §5)."""
    from app.modules.documents import templating

    return sorted(templating.ALLOWED_VARIABLES)


async def duplicate_template(
    db: AsyncSession, *, template_id: int, user_id: int | None = None
) -> Template:
    """«Duplicar» (`docs/03` §3.6): copia la plantilla con su última versión como borrador."""
    template = await _template_or_404(db, template_id)
    clone = Template(
        kind=template.kind,
        name=f"{template.name} (copia)",
        channel=template.channel,
        layout_ref=template.layout_ref,
        is_default=False,
        status=STATUS_BORRADOR,
    )
    db.add(clone)
    await db.flush()
    versions = await list_versions(db, template.id)
    if versions:
        last = versions[-1]
        db.add(
            TemplateVersion(
                template_id=clone.id,
                version=1,
                subject=last.subject,
                body=last.body,
                variables_used=last.variables_used,
                created_by=user_id,
            )
        )
        await db.flush()
    return clone


async def archive_template(db: AsyncSession, *, template_id: int) -> Template:
    """«Archivar» (`docs/03` §3.6): sale del panel de uso sin borrarse."""
    template = await _template_or_404(db, template_id)
    template.status = STATUS_ARCHIVADA
    if template.is_default:
        template.is_default = False
    await db.flush()
    return template


async def restore_version(
    db: AsyncSession, *, template_id: int, version_id: int
) -> Template:
    """«Restaurar versión» (`docs/03` §3.6): la versión vuelve a ser la vigente."""
    template = await _template_or_404(db, template_id)
    version = await _version_or_404(db, template, version_id)
    template.current_version_id = version.id
    await db.flush()
    return template


async def set_default(db: AsyncSession, *, template_id: int) -> Template:
    """«Marcar como predeterminada» (`docs/03` §3.6): una por tipo."""
    template = await _template_or_404(db, template_id)
    template.is_default = True
    await _clear_other_defaults(db, kind=template.kind, keep_id=template.id)
    await db.flush()
    return template


async def publish_version(
    db: AsyncSession, *, template_id: int, version_id: int, user_id: int
) -> Template:
    """Publica (aprueba) una versión: queda como vigente y la plantilla pasa a `activa`."""
    template = await _template_or_404(db, template_id)
    version = await _version_or_404(db, template, version_id)
    if template.channel == CHANNEL_CORREO_TEXTO and not (version.subject or "").strip():
        raise ProblemError(422, "template_incomplete", reason="subject_required")
    if template.kind == "contrato" and template.channel == "pdf":
        clauses = [
            block for block in (version.body if isinstance(version.body, list) else [])
            if isinstance(block, dict) and block.get("tipo") == "clausula"
        ]
        if not clauses:
            raise ProblemError(422, "template_incomplete", reason="clauses_required")
        for block in clauses:
            if not str(block.get("contenido") or "").strip():
                raise ProblemError(
                    422, "template_incomplete", reason="clause_empty", block=str(block.get("id", ""))
                )

    template.current_version_id = version.id
    template.status = STATUS_ACTIVA
    version.approved_by = user_id
    await db.flush()
    return template


async def preview(
    db: AsyncSession, *, template_id: int, version_id: int | None = None
) -> tuple[str, bytes]:
    """Vista previa con datos de ejemplo (`docs/03` §3.6); el render lo hace `documents`."""
    from app.modules.documents import service as documents_service

    template = await _template_or_404(db, template_id)
    version: TemplateVersion | None
    if version_id is not None:
        version = await _version_or_404(db, template, version_id)
    else:
        version = await current_version(db, template)
        if version is None:
            versions = await list_versions(db, template_id)
            version = versions[-1] if versions else None
        if version is None:
            raise ProblemError(422, "template_incomplete", reason="no_versions")
    return await documents_service.render_template_preview(db, template=template, version=version)
