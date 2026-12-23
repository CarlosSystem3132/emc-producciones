"""Venta directa del administrador (`docs/05` §3.7).

Crea o reutiliza la empresa, crea la oportunidad en `vendido`, registra la
reserva como `vendido` y pasa los stands de Disponible a Vendido. Si un stand
dejó de estar disponible, no se registra nada."""


from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company
from app.modules.companies.repository import build_contact, create_company
from app.modules.duplicates.service import register_company_candidates
from app.modules.leads.models import Activity, Lead
from app.modules.leads.service import get_lead_or_404
from app.modules.packages.models import Package
from app.modules.pricing.service import exec_max_discount, resolve_prices
from app.modules.reservations.models import (
    RES_BLOQUEO_TEMPORAL,
    RES_EN_NEGOCIACION,
    RES_RESERVADO,
    Reservation,
)
from app.modules.stands import service as stands_service
from app.modules.stands.models import STAND_RESERVADO, Stand
from app.modules.stands.service import REASON_VENTA_DIRECTA, write_stand_event
from app.modules.users.models import User


async def direct_sale(
    db: AsyncSession,
    *,
    actor: User,
    company_id: int | None,
    company_data: dict[str, Any] | None,
    items: list[dict[str, Any]],
    executive_id: int | None,
    total_amount: Decimal | None,
    advance_amount: Decimal | None,
    currency: str | None,
    sale_date: datetime | None,
    proof_key: str | None,
    contract_key: str | None,
    notes: str | None,
    contact: dict[str, Any] | None,
    exec_max_pct: Decimal,
) -> tuple[Lead, Reservation | None, list[int], list[tuple[int, Decimal | None, dict[str, Any]]]]:
    """Registra la venta directa completa o no registra nada."""
    if company_id is None and company_data is None:
        raise ProblemError(422, "validation_error", reason="company_required")
    data: dict[str, Any] = company_data or {}

    company = None
    matches: list[tuple[int, Decimal | None, dict[str, Any]]] = []
    if company_id is not None:
        company = await db.get(Company, company_id)
        if company is None:
            raise ProblemError(404, "not_found", entity="company")
        # Contacto opcional sobre la empresa existente (`docs/03` §3.5.1).
        if contact and any(value for key, value in contact.items() if key != "is_primary"):
            db.add(build_contact(company.id, contact))
            company.contact_status = "con_contacto"
            await db.flush()
    else:
        company = await create_company(
            db,
            legal_name=data["legal_name"],
            country=data["country"],
            origin="carga_admin",
            created_by=actor.id,
            owner_executive_id=executive_id,
            tax_id=data.get("tax_id"),
            rubro_id=data.get("rubro_id"),
            contact=contact,
        )
        # «Elige o crea la empresa (avisa de duplicados)» (`docs/05` §3.7).
        matches = await register_company_candidates(db, company)

    # Validación total antes de escribir: si algún stand no está disponible, no se registra nada.
    # Los stands se toman en orden ascendente de `id` (`docs/02` §3) para evitar interbloqueos.
    items = sorted(items, key=lambda entry: entry["stand_id"])
    stands: list[Stand] = []
    packages: list[Package | None] = []
    for entry in items:
        stand = await db.get(Stand, entry["stand_id"], with_for_update=True)
        if stand is None or not stand.enabled:
            raise ProblemError(409, "stand_not_available", stand_id=entry["stand_id"])
        if stand.status != "disponible":
            raise ProblemError(409, "stand_not_available", stand_id=entry["stand_id"])
        package = None
        if entry.get("package_id") is not None:
            package = await db.get(Package, entry["package_id"])
            if package is None or not package.active:
                raise ProblemError(422, "validation_error", reason="package_not_available")
        stands.append(stand)
        packages.append(package)

    computed_total = Decimal("0")
    snapshots: list[dict[str, Any]] = []
    for stand, package, entry in zip(stands, packages, items, strict=True):
        _base, final, _discount, snapshot = resolve_prices(
            stand, package,
            entry.get("discount_pct"), entry.get("final_price"),
            is_admin=True, exec_max_pct=exec_max_pct,
        )
        computed_total += final
        snapshots.append(snapshot)

    lead = Lead(
        code="EMC-00000",
        company_id=company.id,
        executive_id=executive_id,
        stage="vendido",
        origin="carga_admin",
        message=notes,
        last_activity_at=utc_now(),
        first_contact_at=utc_now(),
    )
    db.add(lead)
    await db.flush()
    lead.code = f"EMC-{lead.id:05d}"

    first_reservation: Reservation | None = None
    stand_ids: list[int] = []
    # «Anticipo, moneda, fecha» (`docs/03` §3.5.1): la fecha declarada manda.
    sold_at = sale_date or utc_now()
    for stand, package, snapshot in zip(stands, packages, snapshots, strict=True):
        reservation = Reservation(
            lead_id=lead.id,
            stand_id=stand.id,
            package_id=package.id if package is not None else None,
            executive_id=executive_id,
            status="vendido",
            reserved_at=sold_at,
            sold_at=sold_at,
            total_amount=computed_total if first_reservation is None else None,
            advance_amount=advance_amount,
            currency=currency or snapshot["currency"],
            proof_key=proof_key,
            contract_key=contract_key,
            price_snapshot=snapshot,
            notes=notes,
        )
        db.add(reservation)
        if first_reservation is None:
            first_reservation = reservation

        write_stand_event(
            db, stand, "disponible", "vendido",
            actor_kind="usuario", actor_id=actor.id, lead_id=lead.id,
            reason=REASON_VENTA_DIRECTA,
        )
        stand.status = "vendido"
        stand.updated_at = utc_now()
        stand_ids.append(stand.id)

    if total_amount is not None and first_reservation is not None:
        first_reservation.total_amount = total_amount

    company.status = "cliente"
    # Dimensión Seguimiento: la venta queda en la línea de tiempo de la empresa
    # (E4). Sin commit propio: forma parte de la transacción atómica de la venta.
    db.add(
        Activity(
            lead_id=lead.id,
            company_id=company.id,
            user_id=actor.id,
            type="sistema",
            summary=f"Venta directa registrada ({len(stand_ids)} stand(s)).",
            occurred_at=utc_now(),
        )
    )
    audit_service.record(
        db, action="venta_directa_registrada", entity="lead", entity_id=lead.id,
        actor_user_id=actor.id,
        diff={"stands": stand_ids, "company_id": company.id,
              "total": str(computed_total), "advance": str(advance_amount)},
    )
    await db.commit()
    return lead, first_reservation, stand_ids, matches

async def get_reservation_or_404(db: AsyncSession, user: User, reservation_id: int) -> Reservation:
    reservation = await scope.get_reservation(db, user, reservation_id)
    if reservation is None:
        raise ProblemError(404, "not_found", entity="reservation")
    return reservation

async def sell_reservation(
    db: AsyncSession, user: User, reservation_id: int, payload: dict[str, Any]
) -> Reservation:
    """Venta desde una reserva confirmada (`docs/06` AF-07)."""
    reservation = await get_reservation_or_404(db, user, reservation_id)
    if reservation.status != RES_RESERVADO:
        raise ProblemError(409, "conflict", reason="not_confirmed")
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    return await stands_service.sell_reservation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
        total_amount=payload["total_amount"],
        advance_amount=payload.get("advance_amount"),
        currency=payload.get("currency"),
        proof_key=payload.get("proof_key"),
        contract_key=payload.get("contract_key"),
        notes=payload.get("notes"),
    )

async def sell_lead(
    db: AsyncSession,
    user: User,
    lead_id: int,
    payload: dict[str, Any],
) -> tuple[Lead, list[Reservation]]:
    """«Registrar venta» de los stands de una oportunidad (`docs/03` §4.3).

    Venta multi-línea atómica: todas las reservas elegidas pasan de `reservado` a
    `vendido` junto con sus stands, o no se registra nada. El monto total declarado
    (editable con motivo) se guarda en la primera línea y el anticipo solo en la
    primera, para que los reportes no los cuenten dos veces.
    """
    lead = await get_lead_or_404(db, user, lead_id)
    total_amount = payload["total_amount"]
    advance_amount = payload.get("advance_amount")
    if total_amount is None or total_amount <= 0:
        raise ProblemError(422, "validation_error", reason="amount_required")
    if advance_amount is not None and advance_amount > 0 and not payload.get("proof_key"):
        raise ProblemError(422, "validation_error", reason="proof_required")

    entries = sorted(payload.get("items") or [], key=lambda entry: entry["reservation_id"])
    if not entries:
        raise ProblemError(422, "validation_error", reason="items_required")

    # Validación completa antes de escribir (`docs/02` §3): orden por id para evitar
    # interbloqueos. `package_id` indica el paquete final de la línea (None = sin
    # paquete, «Beneficios básicos»).
    seen: set[int] = set()
    plans: list[tuple[Reservation, Stand, Package | None, bool]] = []
    for index, entry in enumerate(entries):
        reservation_id = entry["reservation_id"]
        if reservation_id in seen:
            raise ProblemError(422, "validation_error", reason="duplicate_item")
        seen.add(reservation_id)
        reservation = await get_reservation_or_404(db, user, reservation_id)
        if reservation.lead_id != lead.id:
            raise ProblemError(404, "not_found", entity="reservation")
        if reservation.status != RES_RESERVADO:
            raise ProblemError(409, "conflict", reason="not_confirmed")
        stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
        if stand is None:
            raise ProblemError(404, "not_found", entity="stand")
        if stand.status != STAND_RESERVADO:
            raise ProblemError(409, "conflict", reason="stand_not_reserved")
        package: Package | None = None
        if entry.get("package_id") is not None:
            package = await db.get(Package, entry["package_id"])
            if package is None or not package.active:
                raise ProblemError(422, "validation_error", reason="package_not_available")
        plans.append((reservation, stand, package, index == 0))

    notes = str(payload.get("notes") or "").strip()
    adjust_reason = str(payload.get("adjust_reason") or "").strip()
    if adjust_reason:
        notes = f"{notes} · " if notes else ""
        notes += f"Monto ajustado: {adjust_reason}"

    sold: list[Reservation] = []
    for reservation, stand, package, is_first in plans:
        reservation.package_id = package.id if package is not None else None
        result = await stands_service.sell_reservation(
            db, reservation, stand, lead,
            actor_id=user.id, is_admin=user.role == "admin",
            total_amount=total_amount,
            advance_amount=advance_amount if is_first else None,
            currency=payload.get("currency"),
            proof_key=payload.get("proof_key"),
            contract_key=payload.get("contract_key"),
            notes=notes or None,
            commit=False,
        )
        result.total_amount = total_amount if is_first else None
        sold.append(result)
    await db.commit()
    for row in sold:
        await db.refresh(row)
    return lead, sold


async def release_reservation(
    db: AsyncSession, user: User, reservation_id: int, payload: dict[str, Any]
) -> None:
    """Liberación manual de una reserva activa (`docs/05` §2.5).

    El lead permanece en su etapa salvo que el usuario registre explícitamente un
    descarte con motivo (`docs/06` AF-07).
    """
    reservation = await get_reservation_or_404(db, user, reservation_id)
    if reservation.status not in (RES_BLOQUEO_TEMPORAL, RES_EN_NEGOCIACION, RES_RESERVADO):
        raise ProblemError(409, "conflict", reason="reservation_not_active")
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    await stands_service.release_reservation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
        reason=payload["reason"], to_stage=payload.get("stage"),
    )

async def start_negotiation(db: AsyncSession, user: User, reservation_id: int) -> Reservation:
    """«Iniciar negociación» (`docs/06` AF-07, `docs/05` §1.1).

    El filtro de propietario se aplica al cargar la reserva (`docs/04` §5): el
    ejecutivo solo negocia las de su cartera.
    """
    reservation = await get_reservation_or_404(db, user, reservation_id)
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    return await stands_service.start_negotiation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
    )

async def confirm_reservation(db: AsyncSession, user: User, reservation_id: int) -> Reservation:
    """«Confirmar reserva»: el cliente confirmó formalmente (`docs/06` AF-07)."""
    reservation = await get_reservation_or_404(db, user, reservation_id)
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    return await stands_service.confirm_reservation(
        db, reservation, stand, lead,
        actor_id=user.id, is_admin=user.role == "admin",
    )

async def extend_negotiation(
    db: AsyncSession, user: User, reservation_id: int, payload: dict[str, Any]
) -> Reservation:
    """Extensión del plazo, solo administrador (`docs/12` DEC-08, EMC-017/EMC-018)."""
    if user.role != "admin":
        raise ProblemError(403, "forbidden_role")
    reservation = await get_reservation_or_404(db, user, reservation_id)
    stand = await db.get(Stand, reservation.stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, reservation.lead_id)
    return await stands_service.extend_negotiation(
        db, reservation, stand, lead,
        actor_id=user.id,
        reason=payload["reason"],
        new_expires_at=payload["new_expires_at"],
    )

async def reserve_stand(
    db: AsyncSession, user: User, stand_id: int, payload: dict[str, Any]
) -> Reservation:
    stand = await db.get(Stand, stand_id, with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    lead = await get_lead_or_404(db, user, payload["lead_id"])
    if user.role != "admin" and lead.executive_id != user.id:
        raise ProblemError(404, "not_found", entity="lead")
    package = None
    if payload.get("package_id") is not None:
        package = await db.get(Package, payload["package_id"])
        if package is None or not package.active:
            raise ProblemError(422, "validation_error", reason="package_not_available")
    return await stands_service.reserve_stand(
        db, stand, lead,
        executive_id=user.id, package=package,
        discount_pct=payload.get("discount_pct"), final_price=payload.get("final_price"),
        is_admin=user.role == "admin", exec_max_pct=await exec_max_discount(db),
        notes=payload.get("notes"),
    )
