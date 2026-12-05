"""Oportunidades: creación, etapas de seguimiento y actividades
(`docs/04` §1.3, §3; `docs/05` §4)."""


from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company, Contact
from app.modules.leads.models import Activity, Lead
from app.modules.packages.models import Package
from app.modules.reservations.models import Reservation
from app.modules.stands.service import ensure_lead_item, hold_stand
from app.modules.users.models import User


# Orden de las etapas (`docs/05` §4). `descartado` se alcanza desde cualquier etapa.
STAGE_ORDER = (
    "nuevo",
    "contactado",
    "interesado",
    "propuesta_enviada",
    "negociacion",
    "reservado",
    "vendido",
)
OPEN_STAGES = STAGE_ORDER[:-1]


def _now() -> datetime:
    return datetime.now(UTC)


def set_stage(lead: Lead, stage: str, *, reason: str | None = None) -> None:
    """Cambia la etapa con las reglas de `docs/05` §4.

    Desde cualquier etapa se puede ir a `descartado` (con motivo). El resto solo
    avanza o vuelve a una etapa anterior (liberación de reserva).
    """
    valid = (*STAGE_ORDER, "descartado")
    if stage not in valid:
        raise ProblemError(422, "invalid_stage", stage=stage)
    if stage == "descartado" and not reason:
        raise ProblemError(422, "validation_error", reason="discard_reason_required")
    if lead.stage == "descartado" and stage != "descartado":
        # Reabrir una oportunidad descartada es una etapa anterior válida.
        pass
    if stage != "descartado" and lead.stage != "descartado":
        current = STAGE_ORDER.index(lead.stage) if lead.stage in STAGE_ORDER else 0
        target = STAGE_ORDER.index(stage)
        if target > current + 1:
            raise ProblemError(422, "invalid_stage", stage=stage, reason="skipped_stage")
    lead.stage = stage
    if stage == "descartado":
        lead.discard_reason = reason
    lead.last_activity_at = _now()


async def create_lead(
    db: AsyncSession,
    *,
    company: Company,
    contact: Contact | None,
    origin: str,
    message: str | None,
    executive_id: int | None,
    stands: list[tuple[Stand, Package | None]] | None = None,
    hold_minutes: int = 30,
    is_admin: bool = False,
    exec_max_pct: Decimal = Decimal("0"),
) -> Lead:
    """Crea la oportunidad con código `EMC-00001`, asignación y bloqueo de stands.

    El código se numera con el id de la fila (secuencial y sin carrera).
    Todos los stands se bloquean en orden ascendente de `id` (`docs/02` §3) y la
    transacción es única: si alguno falla, no se guarda nada (AF-01, `docs/06`).
    """
    lead = Lead(
        code="EMC-00000",
        company_id=company.id,
        contact_id=contact.id if contact is not None else None,
        executive_id=executive_id,
        stage="nuevo",
        origin=origin,
        message=message,
        last_activity_at=_now(),
    )
    db.add(lead)
    await db.flush()
    lead.code = f"EMC-{lead.id:05d}"

    if stands:
        for stand, package in sorted(stands, key=lambda pair: pair[0].id):
            await ensure_lead_item(
                db, lead, stand, package,
                is_admin=is_admin, exec_max_pct=exec_max_pct,
            )
            await hold_stand(db, stand.id, lead.id, minutes=hold_minutes)

    audit_service.record_system(
        db, action="lead_creado", entity="lead", entity_id=lead.id,
        diff={"company_id": company.id, "executive_id": executive_id, "origin": origin},
    )
    await db.commit()
    await db.refresh(lead)
    return lead


async def register_activity(
    db: AsyncSession,
    lead: Lead,
    *,
    user_id: int | None,
    activity_type: str,
    summary: str,
    next_action_at: datetime | None = None,
) -> Activity:
    activity = Activity(
        lead_id=lead.id,
        company_id=lead.company_id,
        user_id=user_id,
        type=activity_type,
        summary=summary,
        occurred_at=_now(),
        next_action_at=next_action_at,
    )
    db.add(activity)
    lead.last_activity_at = activity.occurred_at
    if next_action_at is not None:
        lead.next_action_at = next_action_at
    await db.commit()
    await db.refresh(activity)
    return activity


async def _first_contact(db: AsyncSession, lead: Lead, *, user_id: int | None) -> Lead:
    if lead.first_contact_at is None:
        lead.first_contact_at = _now()
    if lead.stage == "nuevo":
        set_stage(lead, "contactado")
    lead.last_activity_at = _now()
    audit_service.record(
        db, action="lead_primer_contacto", entity="lead", entity_id=lead.id, actor_user_id=user_id
    )
    await db.commit()
    await db.refresh(lead)
    return lead


async def discard(db: AsyncSession, lead: Lead, *, user_id: int | None, reason: str) -> Lead:
    """Descarta la oportunidad y libera sus bloqueos temporales (`docs/05` §4)."""
    set_stage(lead, "descartado", reason=reason)
    from app.modules.stands.models import Stand
    from app.modules.stands.service import write_stand_event

    result = await db.execute(
        select(Stand).where(Stand.held_by_lead_id == lead.id, Stand.status == "bloqueado_temporal")
    )
    for stand in result.scalars():
        write_stand_event(
            db, stand, stand.status, "disponible",
            actor_kind="usuario", actor_id=user_id, lead_id=lead.id, reason="descarte",
        )
        stand.status = "disponible"
        stand.hold_expires_at = None
        stand.held_by_lead_id = None
        stand.updated_at = _now()
    audit_service.record(
        db, action="lead_descartado", entity="lead", entity_id=lead.id,
        actor_user_id=user_id, diff={"reason": reason},
    )
    await db.commit()
    await db.refresh(lead)
    return lead

async def get_lead_or_404(db: AsyncSession, user: User, lead_id: int) -> Lead:
    lead = await scope.get_lead(db, user, lead_id)
    if lead is None:
        raise ProblemError(404, "not_found", entity="lead")
    return lead

async def patch_lead(db: AsyncSession, user: User, lead_id: int, payload: dict[str, Any]) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    for field in ("message", "next_action_at", "contact_id"):
        if field in payload and payload[field] is not None:
            setattr(lead, field, payload[field])
    lead.last_activity_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(lead)
    return lead

async def add_activity(
    db: AsyncSession, user: User, lead_id: int, payload: dict[str, Any]
) -> Activity:
    lead = await get_lead_or_404(db, user, lead_id)
    return await register_activity(
        db, lead,
        user_id=user.id,
        activity_type=payload["type"],
        summary=payload["summary"],
        next_action_at=payload.get("next_action_at"),
    )

async def first_contact(db: AsyncSession, user: User, lead_id: int) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    return await _first_contact(db, lead, user_id=user.id)

async def change_stage(
    db: AsyncSession, user: User, lead_id: int, stage: str, reason: str | None
) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    set_stage(lead, stage, reason=reason)
    audit_service.record(
        db, action="lead_etapa", entity="lead", entity_id=lead.id,
        actor_user_id=user.id, diff={"stage": stage, "reason": reason},
    )
    await db.commit()
    await db.refresh(lead)
    return lead

async def discard_lead(db: AsyncSession, user: User, lead_id: int, reason: str) -> Lead:
    lead = await get_lead_or_404(db, user, lead_id)
    active = await db.execute(
        select(Reservation).where(
            Reservation.lead_id == lead.id, Reservation.status.in_(("reservado", "vendido"))
        )
    )
    if active.scalars().first() is not None:
        raise ProblemError(409, "has_active_reservation")
    return await discard(db, lead, user_id=user.id, reason=reason)
