"""Rutas HTTP del módulo `reservations` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.

Las rutas disponibles en las dos superficies (administrador y ejecutivo) tienen
**un único handler** registrado en ambos routers: el rol se exige en el decorador
de cada superficie (`docs/04` §5: rol por ruta) y el alcance de la cartera lo
aplica `app.core.scope` dentro del servicio.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core import scope
from app.core.deps import DbSession, get_current_user, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.leads.schemas import lead_out
from app.modules.leads.service import get_lead_or_404
from app.modules.pricing.service import exec_max_discount
from app.modules.reservations import service as reservations_service
from app.modules.reservations.models import Reservation
from app.modules.reservations.schemas import (
    CancelReservation,
    DirectSale,
    ExtendNegotiation,
    LeadSell,
    ReleaseReservation,
    ReserveStand,
    SellReservation,
    reservation_out,
)
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-reservas"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-reservas"])


# ------------------------------------------------------------- ambas superficies


@exec_router.post(
    "/reservations/{reservation_id}/sell",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/reservations/{reservation_id}/sell", dependencies=[Depends(require_roles("admin"))]
)
async def sell_reservation(
    reservation_id: int,
    payload: SellReservation,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    reservation = await reservations_service.sell_reservation(
        db, user, reservation_id, payload.model_dump()
    )
    return reservation_out(reservation)


@exec_router.post(
    "/leads/{lead_id}/sell",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/leads/{lead_id}/sell", dependencies=[Depends(require_roles("admin"))]
)
async def sell_lead(
    lead_id: int,
    payload: LeadSell,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Registrar venta» de los stands de la oportunidad (`docs/03` §4.3)."""
    lead, sold = await reservations_service.sell_lead(db, user, lead_id, payload.model_dump())
    return {
        "lead": lead_out(lead),
        "reservations": [reservation_out(row) for row in sold],
    }


@exec_router.post(
    "/reservations/{reservation_id}/release",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/reservations/{reservation_id}/release", dependencies=[Depends(require_roles("admin"))]
)
async def release_reservation(
    reservation_id: int,
    payload: ReleaseReservation,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    await reservations_service.release_reservation(db, user, reservation_id, payload.model_dump())
    return {"status": "liberado"}


@exec_router.post(
    "/reservations/{reservation_id}/start-negotiation",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/reservations/{reservation_id}/start-negotiation",
    dependencies=[Depends(require_roles("admin"))],
)
async def start_negotiation(
    reservation_id: int,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Iniciar negociación»: detiene el bloqueo inicial y abre el plazo configurado."""
    reservation = await reservations_service.start_negotiation(db, user, reservation_id)
    return reservation_out(reservation)


@exec_router.post(
    "/reservations/{reservation_id}/confirm",
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
@admin_router.post(
    "/reservations/{reservation_id}/confirm", dependencies=[Depends(require_roles("admin"))]
)
async def confirm_reservation(
    reservation_id: int,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """«Confirmar reserva»: el cliente confirmó; se detiene el vencimiento."""
    reservation = await reservations_service.confirm_reservation(db, user, reservation_id)
    return reservation_out(reservation)


@admin_router.post(
    "/reservations/{reservation_id}/extend-negotiation",
    dependencies=[Depends(require_roles("admin"))],
)
async def extend_negotiation(
    reservation_id: int,
    payload: ExtendNegotiation,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Extensión del plazo, solo administrador, con motivo y auditoría (EMC-018)."""
    reservation = await reservations_service.extend_negotiation(
        db, user, reservation_id, payload.model_dump()
    )
    return reservation_out(reservation)


@exec_router.get("/reservations", dependencies=[Depends(require_roles("ejecutivo", "admin"))])
@admin_router.get("/reservations", dependencies=[Depends(require_roles("admin"))])
async def list_reservations(
    db: DbSession,
    user: User = Depends(get_current_user),
    status: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = scope.reservations(user, select(Reservation))
    if status is not None:
        stmt = stmt.where(Reservation.status == status)
    rows, next_cursor = await paginate(db, stmt, Reservation, cursor, limit)
    return page_dict([reservation_out(r) for r in rows], next_cursor)


# --------------------------------------------------------------- administrador


@admin_router.post(
    "/reservations/{reservation_id}/cancel", dependencies=[Depends(require_roles("admin"))]
)
async def admin_cancel(
    reservation_id: int,
    payload: CancelReservation,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Cancela una reserva o una venta registrada (`docs/05` §3.6)."""
    reservation = await reservations_service.get_reservation_or_404(db, user, reservation_id)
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


@admin_router.post(
    "/reservations/direct-sale",
    status_code=201,
    dependencies=[Depends(require_roles("admin"))],
)
async def admin_register_direct_sale(
    payload: DirectSale, db: DbSession, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    data = payload.model_dump()
    lead, reservation, stand_ids, matches = await reservations_service.direct_sale(
        db,
        actor=user,
        company_id=data.get("company_id"),
        company_data=data.get("company"),
        contact=data.get("contact"),
        items=data["items"],
        executive_id=data.get("executive_id"),
        total_amount=data.get("total_amount"),
        advance_amount=data.get("advance_amount"),
        currency=data.get("currency"),
        sale_date=data.get("sale_date"),
        proof_key=data.get("proof_key"),
        contract_key=data.get("contract_key"),
        notes=data.get("notes"),
        exec_max_pct=await exec_max_discount(db),
    )
    return {
        "lead": lead_out(lead),
        "reservation": reservation_out(reservation) if reservation else None,
        "stands": stand_ids,
        # Aviso de duplicados al crear la empresa (`docs/03` §3.5.1).
        "duplicate_candidates": [
            {"company_id": m[0], "score": str(m[1]), **m[2]} for m in matches
        ],
    }


# ------------------------------------------------------------------- ejecutivo


@exec_router.post(
    "/stands/{stand_id}/reserve",
    status_code=201,
    dependencies=[Depends(require_roles("ejecutivo", "admin"))],
)
async def exec_reserve_stand(
    stand_id: int,
    payload: ReserveStand,
    db: DbSession,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Reserva directa: Disponible → Reservado para una oportunidad propia."""
    reservation = await reservations_service.reserve_stand(db, user, stand_id, payload.model_dump())
    return reservation_out(reservation)
