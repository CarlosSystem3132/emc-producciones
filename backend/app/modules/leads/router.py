"""Rutas HTTP del módulo `leads` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.

Las rutas disponibles en las dos superficies (administrador y ejecutivo) tienen
**un único handler** registrado en ambos routers: el rol se exige en el decorador
de cada superficie (`docs/04` §5: rol por ruta) y el alcance de la cartera lo
aplica `app.core.scope` dentro del servicio.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, client_ip, get_current_user, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.core.public_guard import check_honeypot, check_rate_limit, verify_turnstile
from app.modules.assignment.service import assign_lead
from app.modules.leads import service as leads_service
from app.modules.leads.models import Activity, Lead
from app.modules.leads.schemas import (
    ActivityCreate,
    AddStand,
    ChangeStand,
    ConstanciaRecover,
    Discard,
    LeadPatch,
    PublicRequest,
    Reassign,
    StageChange,
    activity_out,
    lead_out,
)
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-oportunidades"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-oportunidades"])
public_router = APIRouter(prefix="/v1/public", tags=["publico-solicitudes"])


@public_router.post("/requests", status_code=201)
async def public_create_request(
    payload: PublicRequest, request: Request, db: DbSession
) -> dict[str, Any]:
    """Registra una solicitud pública; la API valida y decide el bloqueo."""
    check_honeypot(payload.web)
    check_rate_limit(ip=client_ip(request), email=str(payload.correo))
    await verify_turnstile(payload.turnstile_token, client_ip(request))
    return await leads_service.create_web_request(
        db,
        payload=payload.model_dump(exclude={"web", "turnstile_token", "origin"}),
        idempotency_key=request.headers.get("Idempotency-Key"),
        origin=payload.origin,
    )


@public_router.get("/requests/{code}/constancia")
async def public_constancia(code: str, token: str, db: DbSession) -> Response:
    if not leads_service.validate_constancia_token(code, token):
        raise ProblemError(404, "not_found", entity="document")
    pdf = await leads_service.constancia_pdf_by_code(db, code)
    if pdf is None:
        raise ProblemError(404, "not_found", entity="document")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="constancia-{code}.pdf"'},
    )


@public_router.post("/requests/{code}/constancia-link")
async def public_constancia_link(
    code: str, payload: ConstanciaRecover, request: Request, db: DbSession
) -> dict[str, Any]:
    """Recupera el enlace de la constancia por código (`docs/05` §1.1).

    Para quien cerró la página sin descargarla: devuelve el enlace firmado que
    sirve `GET /v1/public/requests/{code}/constancia`. No se informa si el código
    existe: la respuesta es 404 también cuando el correo no coincide.
    """
    check_rate_limit(ip=client_ip(request), email=str(payload.correo))
    url = await leads_service.signed_constancia_for_contact(
        db, code, str(payload.correo)
    )
    if url is None:
        raise ProblemError(404, "not_found", entity="document")
    return {"constancia_url": url}


# ------------------------------------------------------------- ambas superficies


async def _list_leads(
    db: DbSession,
    user: User,
    *,
    stage: str | None,
    cursor: int | None,
    limit: int | None,
    executive_id: int | None = None,
) -> dict[str, Any]:
    """Listado paginado de oportunidades con alcance de cartera (`docs/04` §5)."""
    stmt = scope.leads(user, select(Lead))
    if stage is not None:
        stmt = stmt.where(Lead.stage == stage)
    if executive_id is not None:
        stmt = stmt.where(Lead.executive_id == executive_id)
    rows, next_cursor = await paginate(db, stmt, Lead, cursor, limit)
    # `items` de cada oportunidad en una sola consulta (`docs/04` §6.4).
    grouped = await leads_service.items_for_leads(db, [lead.id for lead in rows])
    return page_dict(
        [dict(lead_out(lead), items=grouped.get(lead.id, [])) for lead in rows], next_cursor
    )


@exec_router.get("/leads/{lead_id}", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.get("/leads/{lead_id}", dependencies=[Depends(require_roles("admin"))])
async def get_lead(
    lead_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    lead = await leads_service.get_lead_or_404(db, user, lead_id)
    return dict(lead_out(lead), items=await leads_service.items_for_lead(db, lead.id))


@exec_router.patch("/leads/{lead_id}", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.patch("/leads/{lead_id}", dependencies=[Depends(require_roles("admin"))])
async def patch_lead(
    lead_id: int,
    payload: LeadPatch,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    lead = await leads_service.patch_lead(db, user, lead_id, payload.model_dump(exclude_none=True))
    return dict(lead_out(lead), items=await leads_service.items_for_lead(db, lead.id))


@exec_router.post(
    "/leads/{lead_id}/change-stand",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/leads/{lead_id}/change-stand", dependencies=[Depends(require_roles("admin"))]
)
async def change_stand(
    lead_id: int,
    payload: ChangeStand,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Cambiar stand» (`docs/04` §6.4): el nuevo queda Reservado y el anterior Disponible."""
    return await leads_service.change_stand(db, user, lead_id, payload.model_dump(exclude_unset=True))


@exec_router.post(
    "/leads/{lead_id}/add-stand",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post("/leads/{lead_id}/add-stand", dependencies=[Depends(require_roles("admin"))])
async def add_stand(
    lead_id: int,
    payload: AddStand,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Agregar stand» (`docs/04` §6.4): el stand disponible queda Reservado."""
    return await leads_service.add_stand(db, user, lead_id, payload.model_dump(exclude_unset=True))


@exec_router.post(
    "/leads/{lead_id}/activities",
    status_code=201,
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/leads/{lead_id}/activities",
    status_code=201,
    dependencies=[Depends(require_roles("admin"))],
)
async def add_activity(
    lead_id: int,
    payload: ActivityCreate,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    activity = await leads_service.add_activity(db, user, lead_id, payload.model_dump())
    return activity_out(activity)


@exec_router.post(
    "/leads/{lead_id}/first-contact",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/leads/{lead_id}/first-contact", dependencies=[Depends(require_roles("admin"))]
)
async def first_contact(
    lead_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    lead = await leads_service.first_contact(db, user, lead_id)
    return lead_out(lead)


@exec_router.post("/leads/{lead_id}/stage", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.post("/leads/{lead_id}/stage", dependencies=[Depends(require_roles("admin"))])
async def change_stage(
    lead_id: int,
    payload: StageChange,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    lead = await leads_service.change_stage(db, user, lead_id, payload.stage, payload.reason)
    return lead_out(lead)


@exec_router.post("/leads/{lead_id}/discard", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.post("/leads/{lead_id}/discard", dependencies=[Depends(require_roles("admin"))])
async def discard_lead(
    lead_id: int,
    payload: Discard,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    lead = await leads_service.discard_lead(db, user, lead_id, payload.reason)
    return lead_out(lead)


# --------------------------------------------------------------- administrador


@admin_router.get("/leads", dependencies=[Depends(require_roles("admin"))])
async def admin_list_leads(
    db: DbSession,
    user: User = Depends(get_current_user),
    stage: str | None = Query(None),
    executive_id: int | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await _list_leads(
        db, user, stage=stage, executive_id=executive_id, cursor=cursor, limit=limit
    )


@admin_router.post("/leads/{lead_id}/reassign", dependencies=[Depends(require_roles("admin"))])
async def admin_reassign_lead(
    lead_id: int,
    payload: Reassign,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    lead = await leads_service.get_lead_or_404(db, user, lead_id)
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


# ------------------------------------------------------------------- ejecutivo


@exec_router.get("/leads", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
async def exec_list_leads(
    db: DbSession,
    user: User = Depends(get_current_user),
    stage: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    return await _list_leads(db, user, stage=stage, cursor=cursor, limit=limit)


@admin_router.get(
    "/leads/{lead_id}/activities",
    dependencies=[Depends(require_roles("admin"))],
)
@exec_router.get(
    "/leads/{lead_id}/activities",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
async def exec_list_activities(
    lead_id: int,
    db: DbSession,
    user: User = Depends(get_current_user),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    lead = await leads_service.get_lead_or_404(db, user, lead_id)
    stmt = scope.activities(user, select(Activity).where(Activity.lead_id == lead.id))
    rows, next_cursor = await paginate(db, stmt, Activity, cursor, limit)
    return page_dict([activity_out(a) for a in rows], next_cursor)
