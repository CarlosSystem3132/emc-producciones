"""Plano, reservas y perfil del ejecutivo (`docs/04` §6.4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api import actions, serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import ExecutiveProfile, Reservation, Stand, User
from app.pagination import page_dict, paginate
from app.schemas.commercial import ReleaseReservation, ReserveStand, SellReservation
from app.schemas.users import ExecutiveSelfPatch

router = APIRouter(prefix="/v1/exec", tags=["exec-plano"])

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@router.get("/stands")
async def list_stands(
    db: DbSession,
    user: User = ExecUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    """El ejecutivo lee el plano completo pero sin clientes ajenos (`docs/04` §5):
    los datos del titular solo aparecen si el lead es suyo."""
    rows, next_cursor = await paginate(db, select(Stand), Stand, cursor, limit)
    items = [serializers.stand_out(stand) for stand in rows]
    for item, stand in zip(items, rows, strict=True):
        if stand.held_by_lead_id is None:
            continue
        from app.models import Lead

        lead = await db.get(Lead, stand.held_by_lead_id)
        if lead is not None and lead.executive_id != user.id and user.role != "admin":
            item["held_by_lead_id"] = None
    return page_dict(items, next_cursor)


@router.post("/stands/{stand_id}/reserve", status_code=201)
async def reserve_stand(
    stand_id: int, payload: ReserveStand, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Reserva directa: Disponible → Reservado para una oportunidad propia."""
    reservation = await actions.reserve_stand(db, user, stand_id, payload.model_dump())
    return serializers.reservation_out(reservation)


@router.post("/reservations/{reservation_id}/sell")
async def sell(
    reservation_id: int, payload: SellReservation, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    reservation = await actions.sell_reservation(db, user, reservation_id, payload.model_dump())
    return serializers.reservation_out(reservation)


@router.post("/reservations/{reservation_id}/release")
async def release(
    reservation_id: int, payload: ReleaseReservation, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    await actions.release_reservation(db, user, reservation_id, payload.model_dump())
    return {"status": "liberado"}


@router.get("/reservations")
async def list_reservations(
    db: DbSession,
    user: User = ExecUser,
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    from app.repositories import scope

    stmt = scope.reservations(user, select(Reservation))
    if status is not None:
        stmt = stmt.where(Reservation.status == status)
    rows, next_cursor = await paginate(db, stmt, Reservation, cursor, limit)
    return page_dict([serializers.reservation_out(r) for r in rows], next_cursor)


@router.get("/profile")
async def get_profile(db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    profile = await db.get(ExecutiveProfile, user.id)
    return serializers.executive_out(user, profile)


@router.put("/profile")
async def put_profile(
    payload: ExecutiveSelfPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Autoperfil: WhatsApp y asignaciones solo los confirma el administrador
    (`docs/03` §4.5)."""
    if user.role != "ejecutivo":
        raise ProblemError(403, "forbidden_role")
    profile = await db.get(ExecutiveProfile, user.id)
    if profile is None:
        profile = ExecutiveProfile(user_id=user.id, display_name=user.full_name)
        db.add(profile)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(profile, field, value)
    await db.commit()
    return serializers.executive_out(user, profile)
