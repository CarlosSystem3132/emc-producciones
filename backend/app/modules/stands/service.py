"""Máquina de estados de stands, bloqueo atómico y servicio de liberación
(`docs/02` §3, `docs/04` §2, `docs/06` §AF).

Toda transición escribe `stand_events` y `audit_log` en la misma transacción
(`AGENTS.md` regla 9). Las lecturas exponen un bloqueo vencido como disponible;
la corrección nunca depende de n8n (`docs/02` §3)."""


from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Contact
from app.modules.leads.models import Lead, LeadItem
from app.modules.notifications.service import notify_user
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.packages.models import Package
from app.modules.pricing.service import resolve_prices
from app.modules.reservations.models import Reservation
from app.modules.settings import service as settings_service
from app.modules.settings.service import get_setting
from app.modules.stands.models import (
    STAND_BLOQUEADO_TEMPORAL,
    STAND_DISPONIBLE,
    STAND_RESERVADO,
    STAND_VENDIDO,
    Stand,
    StandEvent,
    Zone,
)
from app.modules.templates.models import Template

# Motivos documentados o de operación interna.
REASON_EXPIRACION = "expiracion"
REASON_BLOQUEO_WEB = "bloqueo_web"
REASON_RESERVA = "reserva"
REASON_VENTA = "venta"
REASON_VENTA_DIRECTA = "venta_directa"
REASON_LIBERACION = "liberacion"
REASON_CANCELACION = "cancelacion_venta"

# Transiciones documentadas en `docs/04` §2: (origen, destino) → quién.
TRANSITIONS: dict[tuple[str, str], tuple[str, ...]] = {
    (STAND_DISPONIBLE, STAND_BLOQUEADO_TEMPORAL): ("sistema",),
    (STAND_BLOQUEADO_TEMPORAL, STAND_DISPONIBLE): ("sistema", "ejecutivo", "admin"),
    (STAND_BLOQUEADO_TEMPORAL, STAND_RESERVADO): ("ejecutivo", "admin"),
    (STAND_DISPONIBLE, STAND_RESERVADO): ("ejecutivo", "admin"),
    (STAND_RESERVADO, STAND_VENDIDO): ("ejecutivo", "admin"),
    (STAND_DISPONIBLE, STAND_VENDIDO): ("admin",),
    (STAND_RESERVADO, STAND_DISPONIBLE): ("ejecutivo", "admin"),
    (STAND_VENDIDO, STAND_DISPONIBLE): ("admin",),
}


def public_status(stand: Stand) -> str:
    """Estado que exponen las lecturas: un bloqueo vencido se muestra disponible."""
    if (
        stand.status == STAND_BLOQUEADO_TEMPORAL
        and stand.hold_expires_at is not None
        and stand.hold_expires_at <= utc_now()
    ):
        return STAND_DISPONIBLE
    return stand.status


def public_display_status(stand: Stand) -> str:
    """Los 3 estados públicos del sitio (`docs/03` §0): el bloqueo se publica
    Reservado y un bloqueo vencido se publica Disponible.

    Única fuente para el plano público y las herramientas del chat
    (`app.modules.chat.tools`); no se reimplementa por módulo.
    """
    status = public_status(stand)
    return STAND_RESERVADO if status == STAND_BLOQUEADO_TEMPORAL else status


async def public_stands_data(db: AsyncSession) -> list[dict[str, Any]]:
    """Vista pública de los stands (`docs/04` §6.1): 3 estados, sin datos de clientes.

    El precio es `area_m2 * price_per_m2` (`docs/04` §1.2) y los beneficios son la
    lista estándar configurable (`stand.basic_benefits`). Un paquete no se suma al
    stand: reemplaza su precio (`docs/04` §1.8), de modo que aquí solo se publica el
    precio del stand.
    """
    stands = (
        await db.execute(
            select(Stand, Zone.name)
            .join(Zone, Zone.id == Stand.zone_id)
            .where(Stand.enabled.is_(True))
            .order_by(Stand.id)
        )
    ).all()
    benefits = await get_setting(db, "stand.basic_benefits") or []
    rows: list[dict[str, Any]] = []
    for stand, zone_name in stands:
        rows.append(
            {
                "id": stand.id,
                "code": stand.code,
                "zone": zone_name,
                "location_label": stand.location_label,
                "type": stand.type,
                "area_m2": str(stand.area_m2),
                "price": str(stand.area_m2 * stand.price_per_m2),
                "currency": stand.currency,
                "map_ref": stand.map_ref,
                "benefits": benefits,
                "status": public_display_status(stand),
            }
        )
    return rows


def write_stand_event(
    db: AsyncSession,
    stand: Stand,
    from_status: str | None,
    to_status: str,
    *,
    actor_kind: str | None,
    actor_id: int | None,
    lead_id: int | None,
    reason: str | None,
) -> None:
    db.add(
        StandEvent(
            stand_id=stand.id,
            from_status=from_status,
            to_status=to_status,
            actor_kind=actor_kind,
            actor_id=actor_id,
            lead_id=lead_id,
            reason=reason,
            created_at=utc_now(),
        )
    )
    audit_service.record(
        db,
        action=f"stand_{to_status}",
        entity="stand",
        entity_id=stand.id,
        actor_user_id=actor_id,
        actor_kind=actor_kind or "sistema",
        diff={"from": from_status, "to": to_status, "reason": reason, "lead_id": lead_id},
    )


def _check_transition(from_status: str, to_status: str, role: str) -> None:
    roles = TRANSITIONS.get((from_status, to_status))
    if roles is None:
        raise ProblemError(422, "invalid_transition", from_status=from_status, to_status=to_status)
    if role != "sistema" and role not in roles:
        raise ProblemError(403, "forbidden_role")


async def enqueue_n1(db: AsyncSession, lead: Lead, stand: Stand) -> None:
    """Encola el correo N1 de expiración con clave `N1:{lead}:{stand}` (`docs/02` §3).

    Requiere una plantilla `nutricion` publicada (Fase 3); sin plantilla no hay
    contenido que enviar y no se encola nada.
    """
    idempotency_key = f"N1:{lead.id}:{stand.id}"
    existing = await db.execute(
        select(OutboundMessage).where(OutboundMessage.idempotency_key == idempotency_key)
    )
    if existing.scalar_one_or_none() is not None:
        return

    contact = None
    if lead.contact_id is not None:
        contact = await db.get(Contact, lead.contact_id)
    address = (contact.email if contact else None) or None
    if address is None:
        return

    suppressed = await db.execute(
        select(SuppressionList).where(
            SuppressionList.kind == "email", SuppressionList.value == address
        )
    )
    if suppressed.scalar_one_or_none() is not None:
        return

    template = await db.execute(
        select(Template).where(Template.kind == "nutricion", Template.status == "activa")
    )
    template_row = template.scalars().first()
    if template_row is None or template_row.current_version_id is None:
        return

    from app.modules.templates.models import TemplateVersion

    version = await db.get(TemplateVersion, template_row.current_version_id)
    if version is None:
        return

    subject, body = await _render_n1(db, lead=lead, stand=stand, contact=contact, version=version)
    db.add(
        OutboundMessage(
            company_id=lead.company_id,
            contact_id=lead.contact_id,
            lead_id=lead.id,
            kind="nutricion",
            to_address=address,
            subject=subject,
            body=body,
            status="en_cola",
            scheduled_at=utc_now(),
            idempotency_key=idempotency_key,
        )
    )


async def _render_n1(
    db: AsyncSession,
    *,
    lead: Lead,
    stand: Stand,
    contact: Contact | None,
    version: Any,
) -> tuple[str, str]:
    """Renderiza la plantilla N1 (`docs/03` §5.5) con las variables permitidas."""
    from app.modules.companies.models import Company
    from app.modules.documents import context as doc_context
    from app.modules.documents import templating
    from app.modules.users.models import ExecutiveProfile, User

    company = await db.get(Company, lead.company_id)
    executive = await db.get(User, lead.executive_id) if lead.executive_id else None
    profile = (
        await db.execute(select(ExecutiveProfile).where(ExecutiveProfile.user_id == executive.id))
    ).scalar_one_or_none() if executive is not None else None

    data: dict[str, Any] = {}
    if company is not None:
        data.update(doc_context.company_context(company, contact))
    else:
        data.update(
            {"empresa": {"razon_social": ""}, "contacto": {"saludo": "Estimados señores"}}
        )
    organization = await doc_context.organization_context(db)
    data.update(organization)
    data.update(doc_context.executive_context(executive, profile))
    data["stand"] = {
        "codigo": stand.code, "zona": str(stand.zone_id), "tipo": stand.type,
        "area_m2": str(stand.area_m2), "precio_base": "", "precio_m2": "",
        "beneficios_estandar": "",
    }

    body_template = version.body if isinstance(version.body, str) else str(version.body or "")
    subject = templating.render_string(version.subject or "", data, autoescape=False)
    body = templating.render_string(body_template, data, autoescape=False)
    return subject, body


async def _notify_executive(db: AsyncSession, lead: Lead, kind: str, dedup_key: str) -> None:
    if lead.executive_id is None:
        return
    await notify_user(db, lead.executive_id, kind, {"lead_id": lead.id}, dedup_key)


async def holds_expiring(
    db: AsyncSession, *, minutes: int
) -> list[tuple[Stand, Lead | None]]:
    """Bloqueos con `minutes` o más transcurridos («Stand por expirar», `docs/06` AF-02).

    Solo los que aún están vigentes: un bloqueo vencido ya se expone como
    Disponible en la lectura (`docs/02` §3) y lo persiste `release_expired_holds`.
    """
    span = await hold_minutes(db)
    remaining = max(span - minutes, 0)
    threshold = utc_now() + timedelta(minutes=remaining)
    rows = (
        await db.execute(
            select(Stand, Lead)
            .join(Lead, Lead.id == Stand.held_by_lead_id, isouter=True)
            .where(
                Stand.status == STAND_BLOQUEADO_TEMPORAL,
                Stand.hold_expires_at.is_not(None),
                Stand.hold_expires_at > utc_now(),
                Stand.hold_expires_at <= threshold,
            )
        )
    ).all()
    return [(stand, lead) for stand, lead in rows]


async def hold_stand(
    db: AsyncSession,
    stand_id: int,
    lead_id: int,
    *,
    minutes: int,
    actor_id: int | None = None,
) -> Stand:
    """Bloqueo atómico (`docs/02` §3): cero filas afectadas → conflicto 409.

    Si el bloqueo anterior venció, se persiste su expiración y se encola el N1
    del titular anterior antes de tomarlo. No confirma: la transacción la posee
    el caso de uso que llama (`create_lead` / AF-01), de modo que el bloqueo de
    varios stands es todo o nada (`docs/02` §2).
    """
    now = utc_now()
    stand = await db.get(Stand, stand_id, with_for_update=True)
    if stand is None or not stand.enabled:
        raise ProblemError(404, "not_found", entity="stand")

    if stand.status == STAND_BLOQUEADO_TEMPORAL and stand.hold_expires_at is not None:
        if stand.hold_expires_at > now:
            raise ProblemError(409, "conflict", reason="stand_not_available")
        # Toma de un bloqueo vencido: se registra la expiración del titular anterior.
        previous_lead_id = stand.held_by_lead_id
        write_stand_event(
            db, stand, STAND_BLOQUEADO_TEMPORAL, STAND_DISPONIBLE,
            actor_kind="sistema", actor_id=None, lead_id=previous_lead_id, reason=REASON_EXPIRACION,
        )
        if previous_lead_id is not None:
            previous_lead = await db.get(Lead, previous_lead_id)
            if previous_lead is not None:
                await enqueue_n1(db, previous_lead, stand)
                await _notify_executive(
                    db, previous_lead, "bloqueo_expirado", f"hold-expired:{previous_lead.id}:{stand.id}"
                )
        stand.status = STAND_DISPONIBLE
        stand.hold_expires_at = None
        stand.held_by_lead_id = None
        await db.flush()

    result = await db.execute(
        update(Stand)
        .where(
            Stand.id == stand_id,
            Stand.enabled.is_(True),
            or_(
                Stand.status == STAND_DISPONIBLE,
                (Stand.status == STAND_BLOQUEADO_TEMPORAL) & (Stand.hold_expires_at <= now),
            ),
        )
        .values(
            status=STAND_BLOQUEADO_TEMPORAL,
            hold_expires_at=now + timedelta(minutes=minutes),
            held_by_lead_id=lead_id,
            updated_at=now,
        )
        .returning(Stand.id)
    )
    if result.first() is None:
        raise ProblemError(409, "conflict", reason="stand_not_available")

    await db.refresh(stand)
    write_stand_event(
        db, stand, None, STAND_BLOQUEADO_TEMPORAL,
        actor_kind="sistema", actor_id=actor_id, lead_id=lead_id, reason=REASON_BLOQUEO_WEB,
    )
    return stand


async def ensure_lead_item(
    db: AsyncSession,
    lead: Lead,
    stand: Stand,
    package: Package | None,
    *,
    is_admin: bool,
    exec_max_pct: Decimal,
    discount_pct: Decimal | None = None,
    final_price: Decimal | None = None,
) -> LeadItem:
    """Registra (o actualiza) la línea de la oportunidad con su `price_snapshot`."""
    base, final, computed_discount, snapshot = resolve_prices(
        stand, package, discount_pct, final_price,
        is_admin=is_admin, exec_max_pct=exec_max_pct,
    )
    existing = await db.execute(
        select(LeadItem).where(LeadItem.lead_id == lead.id, LeadItem.stand_id == stand.id)
    )
    item = existing.scalar_one_or_none()
    if item is None:
        item = LeadItem(lead_id=lead.id, stand_id=stand.id)
        db.add(item)
    item.package_id = package.id if package is not None else None
    item.list_price = base
    item.final_price = final
    item.discount_pct = computed_discount
    item.price_snapshot = snapshot
    await db.flush()
    return item


async def _active_reservation(db: AsyncSession, stand_id: int) -> Reservation | None:
    result = await db.execute(
        select(Reservation).where(
            Reservation.stand_id == stand_id,
            Reservation.status.in_(("reservado", "vendido")),
        )
    )
    return result.scalar_one_or_none()


async def reserve_stand(
    db: AsyncSession,
    stand: Stand,
    lead: Lead,
    *,
    executive_id: int | None,
    package: Package | None,
    discount_pct: Decimal | None,
    final_price: Decimal | None,
    is_admin: bool,
    exec_max_pct: Decimal,
    notes: str | None = None,
) -> Reservation:
    """Disponible → Reservado (reserva directa) o Bloqueado temporal del lead → Reservado."""
    _check_transition(stand.status, STAND_RESERVADO, "admin" if is_admin else "ejecutivo")
    if stand.status == STAND_BLOQUEADO_TEMPORAL and stand.held_by_lead_id != lead.id:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    if await _active_reservation(db, stand.id) is not None:
        raise ProblemError(409, "conflict", reason="stand_not_available")

    item = await ensure_lead_item(
        db, lead, stand, package, is_admin=is_admin, exec_max_pct=exec_max_pct,
        discount_pct=discount_pct, final_price=final_price,
    )
    now = utc_now()
    reservation = Reservation(
        lead_id=lead.id,
        stand_id=stand.id,
        package_id=package.id if package is not None else None,
        executive_id=executive_id if executive_id is not None else lead.executive_id,
        status="reservado",
        reserved_at=now,
        currency=item.price_snapshot.get("currency", "$us"),
        price_snapshot=item.price_snapshot,
        notes=notes,
    )
    db.add(reservation)

    from_status = stand.status
    stand.status = STAND_RESERVADO
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    lead.stage = "reservado"
    write_stand_event(
        db, stand, from_status, STAND_RESERVADO,
        actor_kind="usuario", actor_id=executive_id, lead_id=lead.id, reason=REASON_RESERVA,
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation


async def sell_reservation(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int | None,
    is_admin: bool,
    total_amount: Decimal,
    advance_amount: Decimal | None = None,
    currency: str | None = None,
    proof_key: str | None = None,
    contract_key: str | None = None,
    notes: str | None = None,
) -> Reservation:
    """Reservado → Vendido. Exige monto; comprobante si hay anticipo (`docs/04` §2)."""
    _check_transition(stand.status, STAND_VENDIDO, "admin" if is_admin else "ejecutivo")
    if total_amount <= 0:
        raise ProblemError(422, "validation_error", reason="amount_required")
    if advance_amount is not None and advance_amount > 0 and not proof_key:
        raise ProblemError(422, "validation_error", reason="proof_required")

    now = utc_now()
    reservation.status = "vendido"
    reservation.sold_at = now
    reservation.total_amount = total_amount
    reservation.advance_amount = advance_amount
    reservation.currency = currency or reservation.currency
    reservation.proof_key = proof_key
    reservation.contract_key = contract_key
    reservation.notes = notes or reservation.notes

    stand.status = STAND_VENDIDO
    stand.updated_at = now
    lead.stage = "vendido"
    lead.last_activity_at = now
    write_stand_event(
        db, stand, STAND_RESERVADO, STAND_VENDIDO,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_VENTA,
    )
    await db.commit()
    return reservation


async def release_reservation(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int | None,
    is_admin: bool,
    reason: str,
    to_stage: str = "descartado",
) -> None:
    """Reservado → Disponible. La reserva queda `cancelado`; el lead pasa a
    Descartado o a una etapa anterior (`docs/05` §2.5)."""
    _check_transition(stand.status, STAND_DISPONIBLE, "admin" if is_admin else "ejecutivo")
    from app.modules.leads.service import set_stage

    now = utc_now()
    reservation.status = "cancelado"
    stand.status = STAND_DISPONIBLE
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    set_stage(lead, to_stage, reason=reason)
    write_stand_event(
        db, stand, STAND_RESERVADO, STAND_DISPONIBLE,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_LIBERACION,
    )
    await db.commit()


async def cancel_sale(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int,
    reason: str,
    to_stage: str,
) -> None:
    """Vendido → Disponible (solo administrador, con motivo y auditado)."""
    _check_transition(stand.status, STAND_DISPONIBLE, "admin")
    from app.modules.leads.service import set_stage

    now = utc_now()
    reservation.status = "cancelado"
    stand.status = STAND_DISPONIBLE
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    set_stage(lead, to_stage, reason=reason)
    write_stand_event(
        db, stand, STAND_VENDIDO, STAND_DISPONIBLE,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_CANCELACION,
    )
    await db.commit()


async def release_expired_holds(db: AsyncSession) -> int:
    """Servicio de liberación (`docs/02` §3, `docs/06` AF): bloqueos vencidos →
    Disponible, evento `expiracion`, N1 al titular anterior y aviso al ejecutivo.

    Devuelve la cantidad liberada. No depende de n8n para la lectura correcta.
    """
    now = utc_now()
    result = await db.execute(
        select(Stand)
        .where(Stand.status == STAND_BLOQUEADO_TEMPORAL, Stand.hold_expires_at <= now)
        .order_by(Stand.id.asc())
        .with_for_update(skip_locked=True)
    )
    stands = list(result.scalars())
    for stand in stands:
        previous_lead_id = stand.held_by_lead_id
        write_stand_event(
            db, stand, STAND_BLOQUEADO_TEMPORAL, STAND_DISPONIBLE,
            actor_kind="sistema", actor_id=None, lead_id=previous_lead_id,
            reason=REASON_EXPIRACION,
        )
        stand.status = STAND_DISPONIBLE
        stand.hold_expires_at = None
        stand.held_by_lead_id = None
        stand.updated_at = now
        if previous_lead_id is not None:
            lead = await db.get(Lead, previous_lead_id)
            if lead is not None:
                await enqueue_n1(db, lead, stand)
                await _notify_executive(
                    db, lead, "bloqueo_expirado", f"hold-expired:{lead.id}:{stand.id}"
                )
    await db.commit()
    return len(stands)


async def disable_stand(db: AsyncSession, stand: Stand, *, actor_id: int) -> None:
    """El administrador inhabilita un stand si no tiene reserva activa (`docs/04` §2)."""
    if await _active_reservation(db, stand.id) is not None:
        raise ProblemError(409, "has_active_reservation")
    stand.enabled = False
    stand.updated_at = utc_now()
    audit_service.record(
        db, action="stand_disabled", entity="stand", entity_id=stand.id, actor_user_id=actor_id
    )
    await db.commit()


async def manual_transition(
    db: AsyncSession,
    stand: Stand,
    *,
    to_status: str,
    actor_id: int,
    is_admin: bool,
    reason: str | None = None,
    lead_stage: str | None = None,
) -> Stand:
    """Transición administrativa de estados sin reserva previa (`docs/04` §6.3).

    Solo admite las transiciones que no exigen datos de venta: liberación de
    bloqueo, cancelación de reserva y cancelación de venta.
    """
    role = "admin" if is_admin else "ejecutivo"
    _check_transition(stand.status, to_status, role)

    now = utc_now()
    from_status = stand.status
    reservation = await _active_reservation(db, stand.id)
    lead = None
    if stand.held_by_lead_id is not None:
        lead = await db.get(Lead, stand.held_by_lead_id)
    elif reservation is not None:
        lead = await db.get(Lead, reservation.lead_id)

    if to_status == STAND_DISPONIBLE:
        if reservation is not None:
            reservation.status = "cancelado"
            if lead is not None:
                from app.modules.leads.service import set_stage

                set_stage(lead, lead_stage or "descartado", reason=reason or REASON_CANCELACION)
        elif lead is not None and from_status == STAND_BLOQUEADO_TEMPORAL:
            await enqueue_n1(db, lead, stand)
    elif to_status not in (STAND_DISPONIBLE,):
        raise ProblemError(422, "invalid_transition", reason="use_specific_endpoint")

    stand.status = to_status
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    write_stand_event(
        db, stand, from_status, to_status,
        actor_kind="usuario", actor_id=actor_id,
        lead_id=lead.id if lead is not None else None, reason=reason,
    )
    await db.commit()
    return stand

async def hold_minutes(db: AsyncSession) -> int:
    value = await settings_service.get_numeric_setting(db, "hold.minutes", 30)
    return int(value)
