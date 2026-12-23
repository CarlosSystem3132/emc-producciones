"""Máquina de estados de stands, bloqueo atómico y servicio de liberación
(`docs/02` §3, `docs/04` §2, `docs/06` §AF).

Toda transición escribe `stand_events` y `audit_log` en la misma transacción
(`AGENTS.md` regla 9). Las lecturas exponen un bloqueo vencido como disponible;
la corrección nunca depende de n8n (`docs/02` §3)."""


from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Contact
from app.modules.leads.models import LEAD_OPEN_STAGES, Activity, Lead, LeadItem
from app.modules.notifications.service import notify_admins, notify_user
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import SuppressionList
from app.modules.packages.models import Package
from app.modules.pricing.service import resolve_prices
from app.modules.reservations.models import (
    ACTIVE_RESERVATION_STATUSES,
    RES_BLOQUEO_TEMPORAL,
    RES_CANCELADA,
    RES_EN_NEGOCIACION,
    RES_EXPIRADA,
    RES_RESERVADO,
    RES_VENDIDO,
    Reservation,
    ReservationExtension,
)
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
REASON_NEGOCIACION = "negociacion"
REASON_CONFIRMACION = "confirmacion_reserva"
REASON_EXTENSION = "extension_negociacion"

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

    Única fuente para el plano público; no se reimplementa por módulo.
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
    contenido que enviar y no se encola nada. El mensaje sale por el servicio
    central de envío, que fija `From`/`Reply-To` en el buzón EMC (DEC-07) y
    deduplica por la clave de idempotencia.
    """
    idempotency_key = f"N1:{lead.id}:{stand.id}"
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
    await outbound_service.enqueue(
        db,
        kind=outbound_service.KIND_NUTRICION,
        to_address=address,
        subject=subject,
        body=body,
        idempotency_key=idempotency_key,
        company_id=lead.company_id,
        contact_id=lead.contact_id,
        lead_id=lead.id,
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
    zone = await db.get(Zone, stand.zone_id)
    executive = await db.get(User, lead.executive_id) if lead.executive_id else None
    profile = await db.get(ExecutiveProfile, executive.id) if executive is not None else None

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
        "codigo": stand.code, "zona": zone.name if zone is not None else "", "tipo": stand.type,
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
    db: AsyncSession, *, warning_minutes: int
) -> list[tuple[Stand, Lead | None]]:
    """Bloqueos que vencen dentro de `warning_minutes` («Stand por expirar»,
    `docs/06` AF-02 y `docs/05` §2.7).

    Solo los que aún están vigentes: un bloqueo vencido ya se expone como
    Disponible en la lectura (`docs/02` §3) y lo persiste `release_expired_holds`.
    El umbral es configurable (`hold.warning_minutes`, 10 por defecto).
    """
    now = utc_now()
    threshold = now + timedelta(minutes=warning_minutes)
    rows = (
        await db.execute(
            select(Stand, Lead)
            .join(Lead, Lead.id == Stand.held_by_lead_id, isouter=True)
            .where(
                Stand.status == STAND_BLOQUEADO_TEMPORAL,
                Stand.hold_expires_at.is_not(None),
                Stand.hold_expires_at > now,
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
        await _expire_reservation_of_stand(db, stand.id, previous_lead_id)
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
    await _upsert_hold_reservation(db, stand=stand, lead_id=lead_id)
    return stand


async def _upsert_hold_reservation(
    db: AsyncSession, *, stand: Stand, lead_id: int
) -> Reservation:
    """Reserva `bloqueo_temporal` del bloqueo web (`docs/06` AF-07).

    Se crea junto al bloqueo y se fija `initial_hold_expires_at`. Si el lead ya
    tenía la reserva activa del mismo stand (un reintento), se actualiza en vez de
    crear otra fila: el índice único parcial admite una sola reserva activa por stand.
    """
    now = utc_now()
    reservation = await _active_reservation(db, stand.id)
    if reservation is None:
        item = (
            await db.execute(
                select(LeadItem).where(LeadItem.lead_id == lead_id, LeadItem.stand_id == stand.id)
            )
        ).scalar_one_or_none()
        lead = await db.get(Lead, lead_id)
        reservation = Reservation(
            lead_id=lead_id,
            stand_id=stand.id,
            package_id=item.package_id if item is not None else None,
            executive_id=lead.executive_id if lead is not None else None,
            status=RES_BLOQUEO_TEMPORAL,
            reserved_at=now,
            currency=(item.price_snapshot or {}).get("currency", "$us") if item is not None else "$us",
            price_snapshot=item.price_snapshot if item is not None else None,
        )
        db.add(reservation)
    elif reservation.lead_id != lead_id:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    else:
        reservation.status = RES_BLOQUEO_TEMPORAL
    reservation.initial_hold_expires_at = stand.hold_expires_at
    reservation.expired_at = None
    await db.flush()
    return reservation


async def _expire_reservation_of_stand(
    db: AsyncSession, stand_id: int, lead_id: int | None
) -> None:
    """Marca `expirada` la reserva activa del stand liberado (`docs/04` §4.2)."""
    reservation = await _active_reservation(db, stand_id)
    if reservation is None or (lead_id is not None and reservation.lead_id != lead_id):
        return
    reservation.status = RES_EXPIRADA
    reservation.expired_at = utc_now()
    reservation.negotiation_expires_at = None
    await db.flush()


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
            Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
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
    """Reserva directa: inicia negociación con el plazo configurado (`docs/04` §2,
    `docs/05` §2.4).

    Origen `disponible` o `bloqueado_temporal` del mismo lead. La reserva pasa a
    `en_negociacion`, el stand a `reservado` y el lead a `negociacion`. Sin
    `negotiation.minutes` configurado no se permite (`docs/08` §11.3).
    """
    _check_transition(stand.status, STAND_RESERVADO, "admin" if is_admin else "ejecutivo")
    if stand.status == STAND_BLOQUEADO_TEMPORAL and stand.held_by_lead_id != lead.id:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    existing = await _active_reservation(db, stand.id)
    if existing is not None and existing.lead_id != lead.id:
        raise ProblemError(409, "conflict", reason="stand_not_available")

    item = await ensure_lead_item(
        db, lead, stand, package, is_admin=is_admin, exec_max_pct=exec_max_pct,
        discount_pct=discount_pct, final_price=final_price,
    )
    now = utc_now()
    if existing is None:
        reservation = Reservation(
            lead_id=lead.id,
            stand_id=stand.id,
            package_id=package.id if package is not None else None,
            executive_id=executive_id if executive_id is not None else lead.executive_id,
            status=RES_BLOQUEO_TEMPORAL,
            reserved_at=now,
            currency=item.price_snapshot.get("currency", "$us"),
            price_snapshot=item.price_snapshot,
            notes=notes,
        )
        db.add(reservation)
    else:
        reservation = existing
        reservation.notes = notes or reservation.notes
    await _begin_negotiation(db, reservation, now=now)

    from_status = stand.status
    stand.status = STAND_RESERVADO
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    lead.stage = "negociacion"
    write_stand_event(
        db, stand, from_status, STAND_RESERVADO,
        actor_kind="usuario", actor_id=executive_id, lead_id=lead.id, reason=REASON_RESERVA,
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation


async def _negotiation_minutes(db: AsyncSession) -> int:
    """Plazo comercial de negociación; obligatorio antes de usarlo (`docs/12` DEC-01).

    No hay valor productivo supuesto: sin configuración expresa el inicio de
    negociación y la reserva directa se rechazan (`docs/08` §11.3).
    """
    value = await settings_service.get_numeric_setting(db, "negotiation.minutes", 0)
    if value is None or int(value) <= 0:
        raise ProblemError(
            422, "configuration_missing", setting="negotiation.minutes",
            reason="negotiation_minutes_not_configured",
        )
    return int(value)


async def _begin_negotiation(
    db: AsyncSession, reservation: Reservation, *, now: datetime
) -> Reservation:
    """Reserva → `en_negociacion` con el plazo configurado (`docs/04` §4.2)."""
    minutes = await _negotiation_minutes(db)
    reservation.status = RES_EN_NEGOCIACION
    reservation.negotiation_started_at = now
    reservation.negotiation_expires_at = now + timedelta(minutes=minutes)
    reservation.expired_at = None
    await db.flush()
    return reservation


async def _reference_reservation(db: AsyncSession, lead_id: int) -> Reservation | None:
    """Reserva que representa el estado comercial de la oportunidad.

    Preferentemente la confirmada por el cliente; si no, la negociación en curso.
    """
    rows = list(
        (
            await db.execute(
                select(Reservation)
                .where(
                    Reservation.lead_id == lead_id,
                    Reservation.status.in_((RES_RESERVADO, RES_EN_NEGOCIACION)),
                )
                .order_by(Reservation.id.desc())
            )
        ).scalars()
    )
    for reservation in rows:
        if reservation.status == RES_RESERVADO:
            return reservation
    return rows[0] if rows else None


async def _carry_reservation_state(
    db: AsyncSession,
    *,
    lead: Lead,
    stand: Stand,
    item: LeadItem,
    previous: Reservation | None,
    now: datetime,
) -> Reservation:
    """Reserva del stand nuevo en «Cambiar stand» y «Agregar stand» (`docs/04` §6.4).

    El stand nuevo entra en el estado de la oportunidad **sin reiniciar el plazo**:
    - Negociación en curso: misma `negotiation_started_at` y `negotiation_expires_at`
      (`docs/04` §4.2).
    - Reserva ya confirmada por el cliente: el nuevo stand queda confirmado y sin
      temporizador.
    - Sin negociación vigente: se inicia una con `negotiation.minutes` (`docs/04` §2).
    """
    reservation = Reservation(
        lead_id=lead.id,
        stand_id=stand.id,
        package_id=item.package_id,
        executive_id=lead.executive_id,
        status=RES_BLOQUEO_TEMPORAL,
        reserved_at=now,
        currency=item.price_snapshot.get("currency", "$us"),
        price_snapshot=item.price_snapshot,
    )
    db.add(reservation)
    await db.flush()

    source = previous
    if source is None or source.status not in (RES_RESERVADO, RES_EN_NEGOCIACION):
        source = await _reference_reservation(db, lead.id)

    if source is not None and source.status == RES_RESERVADO:
        reservation.status = RES_RESERVADO
        reservation.negotiation_started_at = source.negotiation_started_at
    elif source is not None and source.status == RES_EN_NEGOCIACION:
        reservation.status = RES_EN_NEGOCIACION
        reservation.negotiation_started_at = source.negotiation_started_at
        reservation.negotiation_expires_at = source.negotiation_expires_at
    else:
        await _begin_negotiation(db, reservation, now=now)
    await db.flush()
    return reservation


async def _apply_line_prices(
    db: AsyncSession,
    lead: Lead,
    stand: Stand,
    item: LeadItem,
    package: Package | None,
    *,
    is_admin: bool,
    exec_max_pct: Decimal,
    discount_pct: Decimal | None,
    final_price: Decimal | None,
) -> LeadItem:
    """Recalcula la línea con el stand y el paquete elegidos (`docs/04` §1.8).

    El paquete puede mantenerse o cambiarse. Si el ejecutivo no informa descuento ni
    precio final, se conserva el `discount_pct` ya aprobado para la línea.
    """
    if discount_pct is None and final_price is None:
        discount_pct = item.discount_pct
    base, final, computed, snapshot = resolve_prices(
        stand, package, discount_pct, final_price,
        is_admin=is_admin, exec_max_pct=exec_max_pct,
    )
    item.stand_id = stand.id
    item.package_id = package.id if package is not None else None
    item.list_price = base
    item.final_price = final
    item.discount_pct = computed
    item.price_snapshot = snapshot
    await db.flush()
    return item


async def add_lead_stand(
    db: AsyncSession,
    lead: Lead,
    stand: Stand,
    *,
    package: Package | None,
    actor_id: int,
    is_admin: bool,
    exec_max_pct: Decimal,
    discount_pct: Decimal | None = None,
    final_price: Decimal | None = None,
) -> tuple[LeadItem, Reservation]:
    """Agrega un stand **disponible** a la oportunidad (`docs/04` §6.4).

    El stand nuevo queda **Reservado** y entra en la negociación en curso con el
    mismo vencimiento; sin negociación vigente se abre una con `negotiation.minutes`.
    """
    if lead.stage not in LEAD_OPEN_STAGES:
        raise ProblemError(409, "conflict", reason="lead_not_open")
    if not stand.enabled or stand.status != STAND_DISPONIBLE:
        raise ProblemError(409, "conflict", reason="stand_not_available")

    now = utc_now()
    if await _active_reservation(db, stand.id) is not None:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    item = await ensure_lead_item(
        db, lead, stand, package,
        is_admin=is_admin, exec_max_pct=exec_max_pct,
        discount_pct=discount_pct, final_price=final_price,
    )

    claimed = await db.execute(
        update(Stand)
        .where(Stand.id == stand.id, Stand.enabled.is_(True), Stand.status == STAND_DISPONIBLE)
        .values(status=STAND_RESERVADO, hold_expires_at=None, held_by_lead_id=None, updated_at=now)
        .returning(Stand.id)
    )
    if claimed.first() is None:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    await db.refresh(stand)

    reservation = await _carry_reservation_state(
        db, lead=lead, stand=stand, item=item, previous=None, now=now
    )
    write_stand_event(
        db, stand, STAND_DISPONIBLE, STAND_RESERVADO,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_RESERVA,
    )
    await db.commit()
    await db.refresh(item)
    await db.refresh(reservation)
    return item, reservation


async def change_lead_stand(
    db: AsyncSession,
    lead: Lead,
    item: LeadItem,
    new_stand: Stand,
    *,
    package: Package | None,
    actor_id: int,
    is_admin: bool,
    exec_max_pct: Decimal,
    discount_pct: Decimal | None = None,
    final_price: Decimal | None = None,
) -> tuple[LeadItem, Reservation]:
    """Cambia el stand de una línea por otro **disponible** (`docs/04` §6.4).

    El nuevo queda **Reservado** y el anterior **Disponible**; el paquete se mantiene
    salvo que el ejecutivo indique otro. No se cambia un stand ya **vendido**. El
    precio se recalcula con el nuevo stand y el paquete elegido (`docs/04` §1.8) y el
    vencimiento de la negociación en curso se conserva (`docs/04` §4.2).
    """
    if lead.stage not in LEAD_OPEN_STAGES:
        raise ProblemError(409, "conflict", reason="lead_not_open")
    old_stand = await db.get(Stand, item.stand_id, with_for_update=True)
    if old_stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    if new_stand.id == old_stand.id:
        raise ProblemError(422, "validation_error", reason="same_stand")
    if not new_stand.enabled or new_stand.status != STAND_DISPONIBLE:
        raise ProblemError(409, "conflict", reason="stand_not_available")

    previous = await _active_reservation(db, old_stand.id)
    if previous is not None and previous.status == RES_VENDIDO:
        raise ProblemError(409, "conflict", reason="stand_sold")
    old_status = old_stand.status

    now = utc_now()
    claimed = await db.execute(
        update(Stand)
        .where(Stand.id == new_stand.id, Stand.enabled.is_(True), Stand.status == STAND_DISPONIBLE)
        .values(status=STAND_RESERVADO, hold_expires_at=None, held_by_lead_id=None, updated_at=now)
        .returning(Stand.id)
    )
    if claimed.first() is None:
        raise ProblemError(409, "conflict", reason="stand_not_available")
    await db.refresh(new_stand)

    await _apply_line_prices(
        db, lead, new_stand, item, package,
        is_admin=is_admin, exec_max_pct=exec_max_pct,
        discount_pct=discount_pct, final_price=final_price,
    )

    # El stand nuevo hereda el estado de la reserva que sustituye ANTES de cerrarla.
    reservation = await _carry_reservation_state(
        db, lead=lead, stand=new_stand, item=item, previous=previous, now=now
    )

    # El stand anterior vuelve a Disponible y su reserva se cierra como `cancelada`.
    old_stand.status = STAND_DISPONIBLE
    old_stand.hold_expires_at = None
    old_stand.held_by_lead_id = None
    old_stand.updated_at = now
    write_stand_event(
        db, old_stand, old_status, STAND_DISPONIBLE,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_LIBERACION,
    )
    if previous is not None and previous.id != reservation.id and previous.status != RES_VENDIDO:
        previous.status = RES_CANCELADA
        previous.cancelled_at = now
        previous.negotiation_expires_at = None

    write_stand_event(
        db, new_stand, STAND_DISPONIBLE, STAND_RESERVADO,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_RESERVA,
    )
    await db.commit()
    await db.refresh(item)
    await db.refresh(reservation)
    return item, reservation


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
    commit: bool = True,
) -> Reservation:
    """Reservado → Vendido. Exige monto; comprobante si hay anticipo (`docs/04` §2).

    Solo desde una reserva confirmada (`reservado`): una negociación abierta no se
    vende sin «Confirmar reserva» (`docs/06` AF-07). Con `commit=False` el llamador
    posee la transacción (venta multi-línea de una oportunidad, `docs/03` §4.3).
    """
    if reservation.status != RES_RESERVADO:
        raise ProblemError(409, "conflict", reason="not_confirmed")
    _check_transition(stand.status, STAND_VENDIDO, "admin" if is_admin else "ejecutivo")
    if total_amount <= 0:
        raise ProblemError(422, "validation_error", reason="amount_required")
    if advance_amount is not None and advance_amount > 0 and not proof_key:
        raise ProblemError(422, "validation_error", reason="proof_required")

    now = utc_now()
    reservation.status = RES_VENDIDO
    reservation.sold_at = now
    reservation.negotiation_expires_at = None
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
    # Dimensión Seguimiento: la venta queda en la línea de tiempo de la empresa (E4).
    db.add(
        Activity(
            lead_id=lead.id,
            company_id=lead.company_id,
            user_id=actor_id,
            type="sistema",
            summary=f"Venta registrada del stand {stand.code or stand.id}.",
            occurred_at=now,
        )
    )
    # Auditoría de la venta (`docs/02`: toda transición escribe `audit_log`).
    audit_service.record(
        db, action="venta_registrada", entity="reservation", entity_id=reservation.id,
        actor_user_id=actor_id,
        diff={"stand_id": stand.id, "lead_id": lead.id, "total": str(total_amount)},
    )
    if commit:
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
    to_stage: str | None = None,
) -> None:
    """Reserva activa → Disponible por acción manual (`docs/05` §2.5).

    La reserva queda `cancelada` con `cancelled_at`. El lead **permanece** en su
    etapa salvo que el usuario registre explícitamente descarte con motivo
    (`docs/06` AF-07).
    """
    _check_transition(stand.status, STAND_DISPONIBLE, "admin" if is_admin else "ejecutivo")
    from app.modules.leads.service import set_stage

    now = utc_now()
    from_status = stand.status
    reservation.status = RES_CANCELADA
    reservation.cancelled_at = now
    reservation.negotiation_expires_at = None
    stand.status = STAND_DISPONIBLE
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    if to_stage is not None:
        set_stage(lead, to_stage, reason=reason, force=True)
    write_stand_event(
        db, stand, from_status, STAND_DISPONIBLE,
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
    to_stage: str | None = None,
) -> None:
    """Vendido → Disponible (solo administrador, con motivo y auditado)."""
    _check_transition(stand.status, STAND_DISPONIBLE, "admin")
    from app.modules.leads.service import set_stage

    now = utc_now()
    reservation.status = RES_CANCELADA
    reservation.cancelled_at = now
    stand.status = STAND_DISPONIBLE
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    if to_stage is not None:
        set_stage(lead, to_stage, reason=reason, force=True)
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
        await _expire_reservation_of_stand(db, stand.id, previous_lead_id)
        if previous_lead_id is not None:
            lead = await db.get(Lead, previous_lead_id)
            if lead is not None:
                await enqueue_n1(db, lead, stand)
                await _notify_executive(
                    db, lead, "bloqueo_expirado", f"hold-expired:{lead.id}:{stand.id}"
                )
    await db.commit()
    return len(stands)


async def start_negotiation(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int,
    is_admin: bool,
) -> Reservation:
    """«Iniciar negociación»: el bloqueo inicial se detiene (`docs/06` AF-07).

    Reserva `bloqueo_temporal` → `en_negociacion`, stand → `reservado`, lead →
    `negociacion` y `negotiation_expires_at = now + negotiation.minutes`. Solo
    antes de que venza el bloqueo inicial y con el plazo configurado.
    """
    if reservation.status != RES_BLOQUEO_TEMPORAL:
        raise ProblemError(409, "conflict", reason="not_initial_hold")
    now = utc_now()
    if stand.status != STAND_BLOQUEADO_TEMPORAL or stand.held_by_lead_id != lead.id:
        raise ProblemError(409, "conflict", reason="hold_not_active")
    if stand.hold_expires_at is not None and stand.hold_expires_at <= now:
        raise ProblemError(409, "conflict", reason="hold_expired")
    _check_transition(stand.status, STAND_RESERVADO, "admin" if is_admin else "ejecutivo")

    await _begin_negotiation(db, reservation, now=now)
    stand.status = STAND_RESERVADO
    stand.hold_expires_at = None
    stand.held_by_lead_id = None
    stand.updated_at = now
    from app.modules.leads.service import set_stage

    set_stage(lead, "negociacion", force=True)
    write_stand_event(
        db, stand, STAND_BLOQUEADO_TEMPORAL, STAND_RESERVADO,
        actor_kind="usuario", actor_id=actor_id, lead_id=lead.id, reason=REASON_NEGOCIACION,
    )
    audit_service.record(
        db, action="negociacion_iniciada", entity="reservation", entity_id=reservation.id,
        actor_user_id=actor_id,
        diff={
            "stand_id": stand.id,
            "lead_id": lead.id,
            "negotiation_expires_at": (
                reservation.negotiation_expires_at.isoformat()
                if reservation.negotiation_expires_at is not None
                else None
            ),
        },
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation


async def confirm_reservation(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int,
    is_admin: bool,
) -> Reservation:
    """«Confirmar reserva»: el cliente confirmó formalmente (`docs/06` AF-07).

    `en_negociacion` → `reservado`, se limpia el vencimiento y el stand permanece
    ocupado hasta venta o cancelación.
    """
    if reservation.status != RES_EN_NEGOCIACION:
        raise ProblemError(409, "conflict", reason="not_in_negotiation")
    if stand.status != STAND_RESERVADO:
        raise ProblemError(409, "conflict", reason="stand_not_reserved")

    # El stand no cambia de estado: permanece ocupado hasta venta o cancelación
    # (`docs/04` §2). Solo se registra la confirmación en `audit_log`.
    now = utc_now()
    reservation.status = RES_RESERVADO
    reservation.negotiation_expires_at = None
    from app.modules.leads.service import set_stage

    set_stage(lead, "reservado", force=True)
    audit_service.record(
        db, action="stand_reservado", entity="reservation", entity_id=reservation.id,
        actor_user_id=actor_id,
        diff={"stand_id": stand.id, "lead_id": lead.id, "confirmed_at": now.isoformat()},
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation


async def extend_negotiation(
    db: AsyncSession,
    reservation: Reservation,
    stand: Stand,
    lead: Lead,
    *,
    actor_id: int,
    reason: str,
    new_expires_at: datetime,
) -> Reservation:
    """Extensión excepcional del plazo, solo administrador (`docs/12` DEC-08).

    Cada extensión se registra en `reservation_extensions` con el vencimiento
    anterior y el nuevo, el motivo y el usuario; se audita como
    `negociacion_extendida` (EMC-018).
    """
    if reservation.status != RES_EN_NEGOCIACION:
        raise ProblemError(409, "conflict", reason="not_in_negotiation")
    if not reason.strip():
        raise ProblemError(422, "validation_error", reason="extension_reason_required")
    current = reservation.negotiation_expires_at
    now = utc_now()
    if new_expires_at.tzinfo is None:
        raise ProblemError(422, "validation_error", reason="expiry_timezone_required")
    if new_expires_at <= (current or now):
        raise ProblemError(422, "validation_error", reason="new_expiry_must_be_later")

    db.add(
        ReservationExtension(
            reservation_id=reservation.id,
            old_expires_at=current or now,
            new_expires_at=new_expires_at,
            reason=reason.strip(),
            actor_user_id=actor_id,
            created_at=now,
        )
    )
    reservation.negotiation_expires_at = new_expires_at
    audit_service.record(
        db, action="negociacion_extendida", entity="reservation", entity_id=reservation.id,
        actor_user_id=actor_id,
        diff={
            "stand_id": stand.id,
            "lead_id": lead.id,
            "old_expires_at": (current or now).isoformat(),
            "new_expires_at": new_expires_at.isoformat(),
            "reason": reason.strip(),
        },
    )
    await db.commit()
    await db.refresh(reservation)
    return reservation


async def negotiations_expiring(
    db: AsyncSession, *, warning_minutes: int
) -> list[tuple[Reservation, Stand, Lead]]:
    """Negociaciones que vencen dentro de `warning_minutes` (`docs/06` AF-02).

    Solo las vigentes; el aviso se envía una sola vez por negociación.
    """
    now = utc_now()
    rows = (
        await db.execute(
            select(Reservation, Stand, Lead)
            .join(Stand, Stand.id == Reservation.stand_id)
            .join(Lead, Lead.id == Reservation.lead_id)
            .where(
                Reservation.status == RES_EN_NEGOCIACION,
                Reservation.negotiation_expires_at.is_not(None),
                Reservation.negotiation_expires_at > now,
                Reservation.negotiation_expires_at <= now + timedelta(minutes=warning_minutes),
            )
            .order_by(Reservation.id.asc())
        )
    ).all()
    return [(reservation, stand, lead) for reservation, stand, lead in rows]


async def expire_negotiations(db: AsyncSession) -> int:
    """Vencimiento de negociaciones (`docs/06` AF-07, `docs/04` §4.2).

    La reserva `en_negociacion` pasa a `expirada`, el stand `reservado` se libera y
    se escriben `stand_events` y `audit_log` en la misma transacción. El lead y la
    empresa permanecen en CRM y **no** se descartan (EMC-009). Se procesan en orden
    ascendente de `id` de stand y con bloqueo para evitar carreras con `tick`
    repetidos (`docs/06` §0.3).
    """
    now = utc_now()
    rows = (
        await db.execute(
            select(Reservation, Stand, Lead)
            .join(Stand, Stand.id == Reservation.stand_id)
            .join(Lead, Lead.id == Reservation.lead_id)
            .where(
                Reservation.status == RES_EN_NEGOCIACION,
                Reservation.negotiation_expires_at.is_not(None),
                Reservation.negotiation_expires_at <= now,
            )
            .order_by(Stand.id.asc())
            .with_for_update(skip_locked=True, of=(Reservation, Stand))
        )
    ).all()

    for reservation, stand, lead in rows:
        reservation.status = RES_EXPIRADA
        reservation.expired_at = now
        reservation.negotiation_expires_at = None
        stand.status = STAND_DISPONIBLE
        stand.hold_expires_at = None
        stand.held_by_lead_id = None
        stand.updated_at = now
        write_stand_event(
            db, stand, STAND_RESERVADO, STAND_DISPONIBLE,
            actor_kind="sistema", actor_id=None, lead_id=lead.id, reason=REASON_EXPIRACION,
        )
        db.add(
            Activity(
                lead_id=lead.id,
                company_id=lead.company_id,
                user_id=None,
                type="sistema",
                summary=f"Negociación vencida; stand {stand.code} liberado",
                occurred_at=now,
            )
        )
        audit_service.record_system(
            db, action="negociacion_expirada", entity="reservation", entity_id=reservation.id,
            diff={"stand_id": stand.id, "lead_id": lead.id},
        )
        await _notify_executive(
            db, lead, "negociacion_expirada", f"negotiation-expired:{lead.id}:{stand.id}"
        )
        await notify_admins(
            db, kind="negociacion_expirada",
            payload={"stand": stand.code, "lead": lead.code},
            dedup_key=f"negotiation-expired:{lead.id}:{stand.id}",
        )
    await db.commit()
    return len(rows)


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
    else:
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
