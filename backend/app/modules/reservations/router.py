"""Rutas HTTP del módulo `reservations` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.leads.schemas import lead_out
from app.modules.leads.service import get_lead_or_404
from app.modules.pricing.service import exec_max_discount
from app.modules.reservations.models import Reservation
from app.modules.reservations.schemas import (
    CancelReservation,
    DirectSale,
    ReleaseReservation,
    ReserveStand,
    SellReservation,
    reservation_out,
)
from app.modules.reservations.service import (
    direct_sale,
    get_reservation_or_404,
    release_reservation,
    reserve_stand,
    sell_reservation,
)
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-reservas"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-reservas"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/reservations")
async def admin_list_reservations(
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
    return page_dict([reservation_out(r) for r in rows], next_cursor)


@admin_router.post("/reservations/{reservation_id}/sell")
async def admin_sell(
    reservation_id: int, payload: SellReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    reservation = await sell_reservation(db, user, reservation_id, payload.model_dump())
    return reservation_out(reservation)


@admin_router.post("/reservations/{reservation_id}/release")
async def admin_release(
    reservation_id: int, payload: ReleaseReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    await release_reservation(db, user, reservation_id, payload.model_dump())
    return {"status": "liberado"}


@admin_router.post("/reservations/{reservation_id}/cancel")
async def admin_cancel(
    reservation_id: int, payload: CancelReservation, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """Cancela una reserva o una venta registrada (`docs/05` §3.6)."""
    reservation = await get_reservation_or_404(db, user, reservation_id)
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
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


@admin_router.post("/reservations/direct-sale", status_code=201)
async def admin_register_direct_sale(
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
        exec_max_pct=await exec_max_discount(db),
    )
    return {
        "lead": lead_out(lead),
        "reservation": reservation_out(reservation) if reservation else None,
        "stands": stand_ids,
    }

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.post("/stands/{stand_id}/reserve", status_code=201)
async def exec_reserve_stand(
    stand_id: int, payload: ReserveStand, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Reserva directa: Disponible → Reservado para una oportunidad propia."""
    reservation = await reserve_stand(db, user, stand_id, payload.model_dump())
    return reservation_out(reservation)


@exec_router.post("/reservations/{reservation_id}/sell")
async def exec_sell(
    reservation_id: int, payload: SellReservation, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    reservation = await sell_reservation(db, user, reservation_id, payload.model_dump())
    return reservation_out(reservation)


@exec_router.post("/reservations/{reservation_id}/release")
async def exec_release(
    reservation_id: int, payload: ReleaseReservation, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    await release_reservation(db, user, reservation_id, payload.model_dump())
    return {"status": "liberado"}


@exec_router.get("/reservations")
async def exec_list_reservations(
    db: DbSession,
    user: User = ExecUser,
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    from app.core import scope

    stmt = scope.reservations(user, select(Reservation))
    if status is not None:
        stmt = stmt.where(Reservation.status == status)
    rows, next_cursor = await paginate(db, stmt, Reservation, cursor, limit)
    return page_dict([reservation_out(r) for r in rows], next_cursor)
