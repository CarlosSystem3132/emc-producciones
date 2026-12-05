"""Oportunidades, reservas, ajustes y auditoría del administrador (`docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api import actions, serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import (
    AuditLog,
    Event,
    Lead,
    Reservation,
    Rubro,
    Stand,
    User,
)
from app.pagination import page_dict, paginate
from app.repositories import scope
from app.schemas.commercial import (
    ActivityCreate,
    CancelReservation,
    DirectSale,
    Discard,
    EventPut,
    LeadPatch,
    Reassign,
    ReleaseReservation,
    RubroCreate,
    SellReservation,
    SettingsPut,
    StageChange,
)
from app.services import audit as audit_service
from app.services import settings as settings_service
from app.services import stands as stands_service
from app.services.assignment import assign_lead
from app.services.sales import direct_sale

router = APIRouter(prefix="/v1/admin", tags=["admin-comercial"])

AdminUser = Depends(require_roles("admin"))


@router.get("/leads")
async def list_leads(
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
    return page_dict([serializers.lead_out(lead) for lead in rows], next_cursor)


@router.get("/leads/{lead_id}")
async def get_lead(
    lead_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    lead = await actions.get_lead_or_404(db, user, lead_id)
    return serializers.lead_out(lead)


@router.patch("/leads/{lead_id}")
async def patch_lead(
    lead_id: int, payload: LeadPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await actions.patch_lead(db, user, lead_id, payload.model_dump(exclude_none=True))
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/activities", status_code=201)
async def add_activity(
    lead_id: int, payload: ActivityCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    activity = await actions.add_activity(db, user, lead_id, payload.model_dump())
    return serializers.activity_out(activity)


@router.post("/leads/{lead_id}/first-contact")
async def first_contact(
    lead_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    lead = await actions.first_contact(db, user, lead_id)
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/stage")
async def change_stage(
    lead_id: int, payload: StageChange, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await actions.change_stage(db, user, lead_id, payload.stage, payload.reason)
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/discard")
async def discard(
    lead_id: int, payload: Discard, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await actions.discard_lead(db, user, lead_id, payload.reason)
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/reassign")
async def reassign_lead(
    lead_id: int, payload: Reassign, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    lead = await actions.get_lead_or_404(db, user, lead_id)
    to_executive = payload.executive_id
    if to_executive is not None:
        target = await db.get(User, to_executive)
        if target is None or target.role != "ejecutivo" or target.status != "activo":
            raise ProblemError(422, "validation_error", reason="invalid_executive")
    await assign_lead(
        db, lead, reason="manual", by_user=user.id, to_executive=to_executive
    )
    await db.commit()
    return serializers.lead_out(lead)


@router.get("/reservations")
async def list_reservations(
    db: DbSession,
    user: User = AdminUser,
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = scope.reservations(user, select(Reservation))
    if status is not None:
        stmt = stmt.where(Reservation.status == status)
    rows, next_cursor = await paginate(db, stmt, Reservation, cursor, limit)
    return page_dict([serializers.reservation_out(r) for r in rows], next_cursor)


@router.post("/reservations/{reservation_id}/sell")
async def sell(
    reservation_id: int, payload: SellReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    reservation = await actions.sell_reservation(db, user, reservation_id, payload.model_dump())
    return serializers.reservation_out(reservation)


@router.post("/reservations/{reservation_id}/release")
async def release(
    reservation_id: int, payload: ReleaseReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    await actions.release_reservation(db, user, reservation_id, payload.model_dump())
    return {"status": "liberado"}


@router.post("/reservations/{reservation_id}/cancel")
async def cancel(
    reservation_id: int, payload: CancelReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """Cancela una reserva o una venta registrada (`docs/05` §3.6)."""
    reservation = await actions.get_reservation_or_404(db, user, reservation_id)
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await actions.get_lead_or_404(db, user, reservation.lead_id)
    if reservation.status == "vendido":
        await stands_service.cancel_sale(
            db, reservation, stand, lead,
            actor_id=user.id, reason=payload.reason, to_stage=payload.stage,
        )
    else:
        await stands_service.release_reservation(
            db, reservation, stand, lead,
            actor_id=user.id, is_admin=True,
            reason=payload.reason, to_stage=payload.stage,
        )
    return {"status": "cancelado"}


@router.post("/reservations/direct-sale", status_code=201)
async def register_direct_sale(
    payload: DirectSale, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    data = payload.model_dump()
    lead, reservation, stand_ids = await direct_sale(
        db,
        actor=user,
        company_id=data.get("company_id"),
        company_data=data.get("company"),
        items=data["items"],
        executive_id=data.get("executive_id"),
        total_amount=data.get("total_amount"),
        advance_amount=data.get("advance_amount"),
        proof_key=data.get("proof_key"),
        contract_key=data.get("contract_key"),
        notes=data.get("notes"),
        exec_max_pct=await actions.exec_max_discount(db),
    )
    return {
        "lead": serializers.lead_out(lead),
        "reservation": serializers.reservation_out(reservation) if reservation else None,
        "stands": stand_ids,
    }


@router.get("/settings/{key}")
async def get_setting(
    key: str,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    return {"key": key, "value": await settings_service.get_setting(db, key)}


@router.put("/settings/{key}")
async def put_setting(
    key: str, payload: SettingsPut, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    value = await settings_service.put_setting(db, key, payload.value, user.id)
    audit_service.record(
        db, action="ajuste_actualizado", entity="setting", entity_id=key,
        actor_user_id=user.id, diff={"value": str(payload.value)},
    )
    await db.commit()
    return {"key": key, "value": value}


@router.get("/event")
async def get_event(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    event = (await db.execute(select(Event).order_by(Event.id))).scalars().first()
    if event is None:
        return {"name": None, "event_date": None, "venue": None, "goals": None}
    return {
        "id": event.id, "name": event.name, "event_date": event.event_date,
        "venue": event.venue, "goals": event.goals,
    }


@router.put("/event")
async def put_event(
    payload: EventPut,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    event = (await db.execute(select(Event).order_by(Event.id))).scalars().first()
    if event is None:
        event = Event(name=payload.name)
        db.add(event)
    event.name = payload.name
    event.event_date = payload.event_date
    event.venue = payload.venue
    event.goals = payload.goals
    await db.commit()
    return {
        "id": event.id, "name": event.name, "event_date": event.event_date,
        "venue": event.venue, "goals": event.goals,
    }


@router.get("/rubros")
async def list_rubros(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Rubro), Rubro, cursor, limit)
    return page_dict([serializers.rubro_out(r) for r in rows], next_cursor)


@router.post("/rubros", status_code=201)
async def create_rubro(
    payload: RubroCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    if (await db.execute(select(Rubro).where(Rubro.name == payload.name))).scalar_one_or_none():
        raise ProblemError(409, "conflict", reason="rubro_exists")
    rubro = Rubro(**payload.model_dump())
    db.add(rubro)
    await db.commit()
    return serializers.rubro_out(rubro)


@router.get("/audit")
async def list_audit(
    db: DbSession,
    user: User = AdminUser,
    entity: str | None = Query(None),
    entity_id: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = select(AuditLog)
    if entity is not None:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    rows, next_cursor = await paginate(db, stmt, AuditLog, cursor, limit)
    return page_dict([serializers.audit_out(a) for a in rows], next_cursor)
