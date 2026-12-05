"""Oportunidades: creación, etapas de seguimiento y actividades
(`docs/04` §1.3, §3; `docs/05` §4).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ProblemError
from app.models import Activity, Company, Contact, Lead, Package, Stand
from app.services import audit as audit_service
from app.services.stands import ensure_lead_item, hold_stand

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


async def first_contact(db: AsyncSession, lead: Lead, *, user_id: int | None) -> Lead:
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
    from app.models import Stand
    from app.services.stands import write_stand_event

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
