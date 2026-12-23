"""Rutas HTTP del módulo `companies` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.

Las rutas disponibles en las dos superficies (administrador y ejecutivo) tienen
**un único handler** registrado en ambos routers: el rol se exige en el decorador
de cada superficie (`docs/04` §5: rol por ruta) y el alcance de la cartera lo
aplica `app.core.scope` dentro del servicio.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, or_, select

from app.core import scope
from app.core.deps import DbSession, get_current_user, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import audit_out
from app.modules.companies import repository
from app.modules.companies.models import Company, Contact
from app.modules.companies.schemas import (
    BulkDoNotContact,
    BulkReassign,
    CompanyCreate,
    CompanyInvite,
    CompanyPatch,
    ContactIn,
    ContactPatch,
    DoNotContact,
    company_out,
    contact_out,
)
from app.modules.companies.service import (
    create_company,
    create_contact,
    do_not_contact,
    patch_company,
    patch_contact,
)
from app.modules.companies.states import SALE_STATES, compute_company_states
from app.modules.leads.models import Lead
from app.modules.reservations.models import Reservation
from app.modules.stands.models import Stand
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-empresas"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-empresas"])

_SEGUMIENTO_STAGES_DEPRECATED = ()  # sustituido por SALE_STATES (dimensión Venta)


async def _list_contacts(db: DbSession, user: User, company_id: int) -> dict[str, Any]:
    """Contactos de la empresa (paso 1 del asistente «Nuevo documento», `docs/03` §3.7.1)."""
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    rows = (
        await db.execute(
            select(Contact).where(Contact.company_id == company_id).order_by(
                Contact.is_primary.desc(), Contact.id
            )
        )
    ).scalars().all()
    return {"items": [contact_out(contact) for contact in rows]}


async def _invite_companies(db: DbSession, user: User, payload: CompanyInvite) -> dict[str, Any]:
    from app.modules.outbound import invitations

    result = await invitations.invite_companies(db, user=user, company_ids=list(payload.company_ids))
    return result


async def _create_company_response(
    db: DbSession, user: User, payload: CompanyCreate, *, origin: str
) -> dict[str, Any]:
    """Crea la empresa (admin o ejecutivo) y responde con su ficha y sus duplicados."""
    company, matches = await create_company(db, user, payload.model_dump(), origin=origin)
    states = await compute_company_states(db, [company])
    return {
        **company_out(company, states.get(company.id)),
        "duplicate_candidates": [
            {"company_id": m[0], "score": str(m[1]), **m[2]} for m in matches
        ],
    }


# ------------------------------------------------------------- ambas superficies


@exec_router.post(
    "/companies/bulk-do-not-contact",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/companies/bulk-do-not-contact", dependencies=[Depends(require_roles("admin"))]
)
async def bulk_do_not_contact_route(
    payload: BulkDoNotContact,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Marcar No contactar» masivo: lista de exclusión y cancelación de envíos (AF-09)."""
    marked = 0
    for company_id in payload.company_ids:
        company = await scope.get_company(db, user, company_id)
        if company is None or company.do_not_contact:
            continue
        await repository.mark_do_not_contact(
            db, company, actor_user_id=user.id, reason=payload.reason
        )
        marked += 1
    from app.modules.audit import service as audit_service

    audit_service.record(
        db, action="empresa_no_contactar", entity="company", entity_id="bulk",
        actor_user_id=user.id, diff={"count": marked, "reason": payload.reason},
    )
    await db.commit()
    return {"marked": marked}



@exec_router.get("/companies", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.get("/companies", dependencies=[Depends(require_roles("admin"))])
async def list_companies(
    db: DbSession,
    user: User = Depends(get_current_user),
    sale_state: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(
        db, scope.companies(user, select(Company)), Company, cursor, limit
    )
    states = await compute_company_states(db, rows)
    items = [company_out(c, states.get(c.id)) for c in rows]
    if sale_state is not None:
        if sale_state not in SALE_STATES:
            raise ProblemError(422, "validation_error", reason="unknown_sale_state")
        items = [i for i in items if i["sale_state"] == sale_state]
    return page_dict(items, next_cursor)


async def _global_search(
    db: DbSession, user: User, query: str, limit: int
) -> dict[str, Any]:
    """Búsqueda global de navegación con el alcance de datos del rol actual."""
    term = query.strip()
    if len(term) < 2:
        raise ProblemError(422, "validation_error", field="q")
    escaped_term = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped_term}%"
    items: list[dict[str, Any]] = []

    company_stmt = scope.companies(
        user,
        select(Company)
        .where(Company.legal_name.ilike(pattern))
        .order_by(Company.legal_name)
        .limit(limit),
    )
    for company in (await db.execute(company_stmt)).scalars().all():
        items.append({
            "kind": "company", "id": company.id, "company_id": company.id,
            "label": company.legal_name, "detail": f"Empresa · {company.country}",
        })

    contact_stmt = scope.contacts(
        user,
        select(Contact, Company)
        .join(Company, Company.id == Contact.company_id)
        .where(or_(
            Contact.full_name.ilike(pattern), Contact.email.ilike(pattern),
            Contact.whatsapp_e164.ilike(pattern), Contact.phone.ilike(pattern),
        ))
        .order_by(Contact.full_name, Contact.id)
        .limit(limit),
    )
    for contact, company in (await db.execute(contact_stmt)).all():
        items.append({
            "kind": "contact", "id": contact.id, "company_id": company.id,
            "label": contact.full_name or contact.email or contact.whatsapp_e164 or "Contacto",
            "detail": f"Contacto · {company.legal_name}",
        })

    lead_stmt = scope.leads(
        user,
        select(Lead, Company)
        .join(Company, Company.id == Lead.company_id)
        .where(Lead.code.ilike(pattern))
        .order_by(Lead.id.desc())
        .limit(limit),
    )
    for lead, company in (await db.execute(lead_stmt)).all():
        items.append({
            "kind": "lead", "id": lead.id, "lead_id": lead.id,
            "company_id": company.id, "label": lead.code,
            "detail": f"Oportunidad · {company.legal_name}",
        })

    stand_stmt = select(Stand).where(Stand.code.ilike(pattern)).order_by(Stand.code).limit(limit)
    for stand in (await db.execute(stand_stmt)).scalars().all():
        items.append({
            "kind": "stand", "id": stand.id, "stand_id": stand.id,
            "label": stand.code,
            "detail": f"Stand · {stand.status.replace('_', ' ')}",
        })

    return {"items": items[: limit * 4]}


@exec_router.get("/search", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.get("/search", dependencies=[Depends(require_roles("admin"))])
async def global_search(
    db: DbSession,
    user: User = Depends(get_current_user),
    q: str = Query(..., min_length=2, max_length=80),
    limit: int = Query(6, ge=1, le=10),
) -> dict[str, Any]:
    return await _global_search(db, user, q, limit)


@exec_router.patch("/companies/{company_id}", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.patch("/companies/{company_id}", dependencies=[Depends(require_roles("admin"))])
async def patch_company_route(
    company_id: int,
    payload: CompanyPatch,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    company = await patch_company(db, user, company_id, payload.model_dump(exclude_none=True))
    states = await compute_company_states(db, [company])
    return company_out(company, states.get(company.id))


@exec_router.post(
    "/companies/{company_id}/do-not-contact",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/companies/{company_id}/do-not-contact", dependencies=[Depends(require_roles("admin"))]
)
async def do_not_contact_route(
    company_id: int,
    payload: DoNotContact,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    company = await do_not_contact(db, user, company_id, payload.reason)
    return company_out(company)


@exec_router.get(
    "/companies/{company_id}/contacts",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.get(
    "/companies/{company_id}/contacts", dependencies=[Depends(require_roles("admin"))]
)
async def list_contacts(
    company_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await _list_contacts(db, user, company_id)


@exec_router.post(
    "/companies/{company_id}/contacts",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/companies/{company_id}/contacts", dependencies=[Depends(require_roles("admin"))]
)
async def create_contact_route(
    company_id: int,
    payload: ContactIn,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Agregar contacto» (`docs/03` §3.2 Resumen)."""
    contact = await create_contact(db, user, company_id, payload.model_dump())
    return contact_out(contact)


@exec_router.patch(
    "/companies/{company_id}/contacts/{contact_id}",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.patch(
    "/companies/{company_id}/contacts/{contact_id}",
    dependencies=[Depends(require_roles("admin"))],
)
async def patch_contact_route(
    company_id: int,
    contact_id: int,
    payload: ContactPatch,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Editar contacto» y marcar «principal» (`docs/03` §3.2 Resumen)."""
    contact = await patch_contact(
        db, user, company_id, contact_id, payload.model_dump(exclude_none=True)
    )
    return contact_out(contact)


@exec_router.get(
    "/companies/{company_id}/history",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.get(
    "/companies/{company_id}/history", dependencies=[Depends(require_roles("admin"))]
)
async def company_history(
    company_id: int, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """Pestaña «Historial» de la ventana de la empresa (`docs/03` §3.2 y §4.2):
    auditoría de la empresa, sus oportunidades y sus reservas."""
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    lead_ids = [
        row[0]
        for row in (
            await db.execute(select(Lead.id).where(Lead.company_id == company_id))
        ).all()
    ]
    reservation_ids: list[int] = []
    if lead_ids:
        reservation_ids = [
            row[0]
            for row in (
                await db.execute(select(Reservation.id).where(Reservation.lead_id.in_(lead_ids)))
            ).all()
        ]
    id_sets = {
        "company": [str(company_id)],
        "lead": [str(value) for value in lead_ids],
        "reservation": [str(value) for value in reservation_ids],
    }
    clauses = [
        and_(AuditLog.entity == entity, AuditLog.entity_id.in_(ids))
        for entity, ids in id_sets.items()
        if ids
    ]
    stmt = select(AuditLog).where(or_(*clauses)).order_by(AuditLog.id.desc()).limit(50)
    rows = (await db.execute(stmt)).scalars().all()
    return {"items": [audit_out(row) for row in rows]}


@exec_router.post("/companies/invite", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.post("/companies/invite", dependencies=[Depends(require_roles("admin"))])
async def invite_companies(
    payload: CompanyInvite, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """El ejecutivo solo invita su cartera (`docs/04` §5)."""
    return await _invite_companies(db, user, payload)


# --------------------------------------------------------------- administrador


@admin_router.post("/companies", status_code=201, dependencies=[Depends(require_roles("admin"))])
async def admin_create_company(
    payload: CompanyCreate,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return await _create_company_response(db, user, payload, origin="carga_admin")


@admin_router.post("/companies/bulk-reassign", dependencies=[Depends(require_roles("admin"))])
async def admin_bulk_reassign(
    payload: BulkReassign,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if payload.assignment_mode == "ejecutivo_especifico" and payload.executive_id is None:
        raise ProblemError(422, "validation_error", field="executive_id")
    from app.modules.assignment.service import choose_executive

    reassigned = 0
    for company_id in payload.company_ids:
        company = await db.get(Company, company_id)
        if company is None:
            continue
        if payload.assignment_mode == "equitativa":
            # Reparto por menor cartera activa (`docs/03` §3.2.2).
            company.owner_executive_id = await choose_executive(db)
        else:
            company.owner_executive_id = payload.executive_id
        reassigned += 1
    from app.modules.audit import service as audit_service

    audit_service.record(
        db, action="empresa_reasignada", entity="company", entity_id="bulk",
        actor_user_id=user.id,
        diff={
            "executive_id": payload.executive_id,
            "assignment_mode": payload.assignment_mode,
            "count": reassigned,
        },
    )
    await db.commit()
    return {"reassigned": reassigned}


# ------------------------------------------------------------------- ejecutivo


@exec_router.post("/companies", status_code=201, dependencies=[Depends(require_roles("ejecutivo", "admin"))])
async def exec_create_company(
    payload: CompanyCreate, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    return await _create_company_response(db, user, payload, origin="carga_ejecutivo")
