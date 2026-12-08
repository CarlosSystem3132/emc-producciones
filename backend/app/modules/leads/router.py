"""Rutas HTTP del módulo `leads` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, client_ip, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.core.public_guard import check_honeypot, check_rate_limit, verify_turnstile
from app.modules.assignment.service import assign_lead
from app.modules.leads.models import Activity, Lead
from app.modules.leads.schemas import (
    ActivityCreate,
    Discard,
    LeadPatch,
    PublicRequest,
    Reassign,
    StageChange,
    activity_out,
    lead_out,
)
from app.modules.leads.service import (
    add_activity,
    change_stage,
    constancia_pdf_by_code,
    create_web_request,
    discard_lead,
    first_contact,
    get_lead_or_404,
    patch_lead,
    validate_constancia_token,
)
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-oportunidades"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-oportunidades"])
public_router = APIRouter(prefix="/v1/public", tags=["publico-solicitudes"])


AdminUser = Depends(require_roles("admin"))


@public_router.post("/requests", status_code=201)
async def public_create_request(
    payload: PublicRequest, request: Request, db: DbSession
) -> dict[str, Any]:
    """Registra una solicitud pública; la API valida y decide el bloqueo."""
    check_honeypot(payload.web)
    check_rate_limit(ip=client_ip(request), email=str(payload.correo))
    await verify_turnstile(payload.turnstile_token, client_ip(request))
    return await create_web_request(
        db,
        payload=payload.model_dump(exclude={"web", "turnstile_token", "origin"}),
        idempotency_key=request.headers.get("Idempotency-Key"),
        origin=payload.origin,
    )


@public_router.get("/requests/{code}/constancia")
async def public_constancia(code: str, token: str, db: DbSession) -> Response:
    if not validate_constancia_token(code, token):
        raise ProblemError(404, "not_found", entity="document")
    pdf = await constancia_pdf_by_code(db, code)
    if pdf is None:
        raise ProblemError(404, "not_found", entity="document")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="constancia-{code}.pdf"'},
    )


@admin_router.get("/leads")
async def admin_list_leads(
    db: DbSession,
    user: User = AdminUser,
    stage: str | None = Query(None),
    executive_id: int | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = scope.leads(user, select(Lead))
    if stage is not None:
        stmt = stmt.where(Lead.stage == stage)
    if executive_id is not None:
        stmt = stmt.where(Lead.executive_id == executive_id)
    rows, next_cursor = await paginate(db, stmt, Lead, cursor, limit)
    return page_dict([lead_out(lead) for lead in rows], next_cursor)


@admin_router.get("/leads/{lead_id}")
async def admin_get_lead(
    lead_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    lead = await get_lead_or_404(db, user, lead_id)
    return lead_out(lead)


@admin_router.patch("/leads/{lead_id}")
async def admin_patch_lead(
    lead_id: int, payload: LeadPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await patch_lead(db, user, lead_id, payload.model_dump(exclude_none=True))
    return lead_out(lead)


@admin_router.post("/leads/{lead_id}/activities", status_code=201)
async def admin_add_activity(
    lead_id: int, payload: ActivityCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    activity = await add_activity(db, user, lead_id, payload.model_dump())
    return activity_out(activity)


@admin_router.post("/leads/{lead_id}/first-contact")
async def admin_first_contact(
    lead_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    lead = await first_contact(db, user, lead_id)
    return lead_out(lead)


@admin_router.post("/leads/{lead_id}/stage")
async def admin_change_stage(
    lead_id: int, payload: StageChange, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await change_stage(db, user, lead_id, payload.stage, payload.reason)
    return lead_out(lead)


@admin_router.post("/leads/{lead_id}/discard")
async def admin_discard(
    lead_id: int, payload: Discard, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await discard_lead(db, user, lead_id, payload.reason)
    return lead_out(lead)


@admin_router.post("/leads/{lead_id}/reassign")
async def admin_reassign_lead(
    lead_id: int, payload: Reassign, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await get_lead_or_404(db, user, lead_id)
    to_executive = payload.executive_id
    if to_executive is not None:
        target = await db.get(User, to_executive)
        if target is None or target.role != "ejecutivo" or target.status != "activo":
            raise ProblemError(422, "validation_error", reason="invalid_executive")
    await assign_lead(
        db, lead, reason="manual", by_user=user.id, to_executive=to_executive
    )
    await db.commit()
    return lead_out(lead)

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.get("/leads")
async def exec_list_leads(
    db: DbSession,
    user: User = ExecUser,
    stage: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = scope.leads(user, select(Lead))
    if stage is not None:
        stmt = stmt.where(Lead.stage == stage)
    rows, next_cursor = await paginate(db, stmt, Lead, cursor, limit)
    return page_dict([lead_out(lead) for lead in rows], next_cursor)


@exec_router.get("/leads/{lead_id}")
async def exec_get_lead(lead_id: int, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    lead = await get_lead_or_404(db, user, lead_id)
    return lead_out(lead)


@exec_router.patch("/leads/{lead_id}")
async def exec_patch_lead(
    lead_id: int, payload: LeadPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await patch_lead(db, user, lead_id, payload.model_dump(exclude_none=True))
    return lead_out(lead)


@exec_router.post("/leads/{lead_id}/activities", status_code=201)
async def exec_add_activity(
    lead_id: int, payload: ActivityCreate, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    activity = await add_activity(db, user, lead_id, payload.model_dump())
    return activity_out(activity)


@exec_router.post("/leads/{lead_id}/first-contact")
async def exec_first_contact(lead_id: int, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    lead = await first_contact(db, user, lead_id)
    return lead_out(lead)


@exec_router.post("/leads/{lead_id}/stage")
async def exec_change_stage(
    lead_id: int, payload: StageChange, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await change_stage(db, user, lead_id, payload.stage, payload.reason)
    return lead_out(lead)


@exec_router.post("/leads/{lead_id}/discard")
async def exec_discard(
    lead_id: int, payload: Discard, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await discard_lead(db, user, lead_id, payload.reason)
    return lead_out(lead)


@exec_router.get("/leads/{lead_id}/activities")
async def exec_list_activities(
    lead_id: int,
    db: DbSession,
    user: User = ExecUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    lead = await get_lead_or_404(db, user, lead_id)
    stmt = scope.activities(user, select(Activity).where(Activity.lead_id == lead.id))
    rows, next_cursor = await paginate(db, stmt, Activity, cursor, limit)
    return page_dict([activity_out(a) for a in rows], next_cursor)
