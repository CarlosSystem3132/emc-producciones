"""Oportunidades: creación, etapas de seguimiento y actividades
(`docs/04` §1.3, §3; `docs/05` §4)."""


from __future__ import annotations

import hashlib
import hmac
from datetime import datetime
from decimal import Decimal
from typing import Any
from urllib.parse import quote

import phonenumbers
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import scope
from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company, Contact
from app.modules.leads.models import Activity, Lead, LeadItem
from app.modules.packages.models import Package
from app.modules.pricing.service import exec_max_discount
from app.modules.reservations.models import Reservation
from app.modules.stands.models import Stand
from app.modules.stands.service import add_lead_stand, change_lead_stand, ensure_lead_item, hold_stand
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


def set_stage(lead: Lead, stage: str, *, reason: str | None = None, force: bool = False) -> None:
    """Cambia la etapa con las reglas de `docs/05` §4.

    Desde cualquier etapa se puede ir a `descartado` (con motivo). El resto solo
    avanza o vuelve a una etapa anterior (liberación de reserva). `force=True` es
    para las transiciones que impone un flujo documentado —«Iniciar negociación»,
    «Confirmar reserva» y sus vencimientos— que fijan la etapa sin recorrer las
    intermedias (`docs/05` §1.1 y §2.3).
    """
    valid = (*STAGE_ORDER, "descartado")
    if stage not in valid:
        raise ProblemError(422, "invalid_stage", stage=stage)
    if stage == "descartado" and not reason:
        raise ProblemError(422, "validation_error", reason="discard_reason_required")
    if stage != "descartado" and lead.stage != "descartado" and not force:
        current = STAGE_ORDER.index(lead.stage) if lead.stage in STAGE_ORDER else 0
        target = STAGE_ORDER.index(stage)
        if target > current + 1:
            raise ProblemError(422, "invalid_stage", stage=stage, reason="skipped_stage")
    lead.stage = stage
    if stage == "descartado":
        lead.discard_reason = reason
    lead.last_activity_at = utc_now()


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
    commit: bool = True,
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
        # E3: la oportunidad hereda el ejecutivo propietario de la empresa para que
        # Empresas, Oportunidades, Reservas y Ventas muestren el mismo ejecutivo.
        executive_id=executive_id if executive_id is not None else company.owner_executive_id,
        stage="nuevo",
        origin=origin,
        message=message,
        last_activity_at=utc_now(),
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
    if commit:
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
        occurred_at=utc_now(),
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
        lead.first_contact_at = utc_now()
    if lead.stage == "nuevo":
        set_stage(lead, "contactado")
    lead.last_activity_at = utc_now()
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
        stand.updated_at = utc_now()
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
    lead.last_activity_at = utc_now()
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


# ---------------------------------------------------------------------------
# Solicitud web (AF-01, `docs/06` §2 / `docs/02` §2)
# ---------------------------------------------------------------------------


def _whatsapp_e164(raw: str) -> str:
    try:
        parsed = phonenumbers.parse(raw, None)
    except phonenumbers.NumberParseException as exc:
        raise ProblemError(422, "validation_error", field="whatsapp") from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ProblemError(422, "validation_error", field="whatsapp")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def signed_constancia_url(code: str) -> str:
    """Enlace firmado de la constancia (`docs/04` §6.1: «PDF por URL firmada»)."""
    secret = get_settings().signing_secret
    token = hmac.new(secret.encode(), code.encode(), hashlib.sha256).hexdigest()[:32]
    return f"/v1/public/requests/{code}/constancia?token={token}"


def validate_constancia_token(code: str, token: str) -> bool:
    expected = hmac.new(
        get_settings().signing_secret.encode(), code.encode(), hashlib.sha256
    ).hexdigest()[:32]
    return hmac.compare_digest(expected, token)


async def _saludo_contacto(contact: Contact | None, company: Company) -> str:
    if contact is not None and contact.full_name:
        return f"Estimado(a) {contact.full_name}"
    return f"Estimados señores de {company.legal_name}"


async def _correo_confirmacion(
    db: AsyncSession,
    *,
    codigo_doc: str,
    company: Company,
    contact: Contact | None,
    executive_profile: object | None,
    executive_user: User | None,
    hold_minutes: int,
) -> tuple[str, str]:
    """Texto plano de confirmación según `docs/03` §5.6 (con constancia adjunta)."""
    from app.modules.documents import context as doc_context
    from app.modules.settings.service import get_setting

    evento = await doc_context.event_context(db)
    nombre_evento = evento["nombre"]
    org = await get_setting(db, "org.profile")
    remitente = (
        str((org or {}).get("legal_name") or "EMC Producciones")
        if isinstance(org, dict)
        else "EMC Producciones"
    )
    legal = await get_setting(db, "legal.texts")
    leyenda = str((legal or {}).get("leyenda_constancia") or "").strip() if isinstance(legal, dict) else ""

    nombre = getattr(executive_user, "full_name", None) or "su ejecutivo asignado"
    whatsapp = getattr(executive_profile, "whatsapp_e164", None) or "por WhatsApp"
    correo = getattr(executive_profile, "public_email", None) or (
        getattr(executive_user, "email", None) or ""
    )
    saludo = await _saludo_contacto(contact, company)
    aviso = leyenda or "Esta solicitud está sujeta a validación y no constituye una venta confirmada."

    asunto = f"Recibimos su solicitud {codigo_doc} — {nombre_evento}"
    cuerpo = (
        f"{saludo}: registramos su solicitud; el detalle está en la constancia adjunta.\n"
        f"El bloqueo es válido por {hold_minutes} minutos. Su ejecutivo es {nombre} "
        f"({whatsapp}, {correo}) y se comunicará con usted.\n"
        f"{aviso}\n"
        f"{remitente}"
    )
    return asunto, cuerpo


async def create_web_request(
    db: AsyncSession,
    *,
    payload: dict[str, Any],
    idempotency_key: str | None,
    origin: str = "web",
    created_by: int | None = None,
) -> dict[str, Any]:
    """AF-01: solicitud web con o sin stands (`docs/06` §2, `docs/02` §2).

    Transacción única: si algún stand no se puede bloquear, no se guarda nada
    y se responde 409. La respuesta queda bajo `Idempotency-Key` (`docs/04` §6).

    `origin` es el origen del lead (`docs/04` §1.3): `web`, `whatsapp` o `chat`.
    Con `conversation_id` se vincula la conversación del chat que la originó
    (AF-06, `docs/06` §2).
    """
    from app.modules.assignment.service import assign_lead
    from app.modules.companies import repository as companies_repo
    from app.modules.companies.models import Company, Contact, Rubro
    from app.modules.documents import service as documents_service
    from app.modules.duplicates.service import find_duplicate_signals, register_company_candidates
    from app.modules.notifications.service import notify_user
    from app.modules.outbound import service as outbound_service
    from app.modules.packages.models import Package
    from app.modules.stands.models import Stand
    from app.modules.users.models import ExecutiveProfile, User

    if origin not in {"web", "whatsapp", "chat"}:
        raise ProblemError(422, "validation_error", field="origin")

    if idempotency_key:
        from app.modules.leads.models import IdempotencyKey

        stored = await db.get(IdempotencyKey, idempotency_key)
        if stored is not None:
            return dict(stored.response)

    legal_name = str(payload["empresa"]).strip()
    email = str(payload["correo"]).strip().lower()
    whatsapp = _whatsapp_e164(str(payload["whatsapp"]).strip())
    country = str(payload["pais"]).strip()
    rubro_name = str(payload.get("rubro") or "").strip()
    stand_items: list[dict[str, Any]] = payload.get("stands") or []

    max_stands = 3
    from app.modules.settings.service import get_setting

    configured_max = await get_setting(db, "hold.max_stands")
    if isinstance(configured_max, int):
        max_stands = configured_max
    if len(stand_items) > max_stands:
        raise ProblemError(422, "validation_error", reason="too_many_stands")

    normalized = companies_repo.normalize_name(legal_name)

    # 1) Busca empresa por correo, teléfono, nombre normalizado o similitud (§4).
    matches = await find_duplicate_signals(
        db,
        legal_name=legal_name,
        normalized_name=normalized,
        tax_id=None,
        emails=[email],
        phones=[whatsapp],
    )
    strong_ids: list[int] = []
    for company_id, _score, signals in matches:
        kinds = {next(iter(sig)) for sig in signals.get("signals", [])}
        if kinds & {"correo", "telefono", "nit", "nombre_normalizado"}:
            strong_ids.append(company_id)

    company: Company | None = None
    if strong_ids:
        company = await db.get(Company, strong_ids[0])
    if company is not None:
        # Empresa existente: se reutiliza y se avisa al administrador.
        from app.modules.notifications.service import notify_admins

        await notify_admins(
            db, "solicitud_empresa_existente",
            {"company_id": company.id, "lead_email": email},
            dedup_key=f"solicitud-existente:{company.id}:{email}",
        )
    else:
        rubro_id = None
        if rubro_name and rubro_name.lower() != "otro":
            rubro = (
                await db.execute(select(Rubro).where(Rubro.name.ilike(rubro_name)))
            ).scalar_one_or_none()
            if rubro is None or not rubro.active:
                raise ProblemError(422, "validation_error", field="rubro")
            rubro_id = rubro.id
        company = await companies_repo.create_company(
            db,
            legal_name=legal_name,
            country=country,
            origin=origin,
            created_by=created_by,
            rubro_id=rubro_id,
            contact={
                "email": email, "whatsapp_e164": whatsapp,
                "is_primary": True, "email_valid": True,
            },
        )
        # Si es dudosa, quedan los candidatos de duplicado sin fusionar (§4).
        if matches:
            await register_company_candidates(db, company)

    # 2) Contacto (sin nombre; el ejecutivo completa los datos) y lead.
    contact = (
        await db.execute(
            select(Contact).where(
                Contact.company_id == company.id, Contact.email == email
            )
        )
    ).scalars().first()
    if contact is None:
        contact = companies_repo.build_contact(
            company.id, {"email": email, "whatsapp_e164": whatsapp, "is_primary": True}
        )
        db.add(contact)
        await db.flush()
        if company.contact_status != "con_contacto":
            company.contact_status = "con_contacto"

    hold_minutes = int(await get_setting(db, "hold.minutes") or 30)

    stands: list[tuple[Stand, Package | None]] = []
    for item in sorted(stand_items, key=lambda entry: int(entry["stand_id"])):
        stand = await db.get(Stand, int(item["stand_id"]))
        if stand is None:
            raise ProblemError(422, "validation_error", reason="unknown_stand")
        package = None
        if item.get("package_id") is not None:
            package = await db.get(Package, int(item["package_id"]))
            if package is None or not package.active:
                raise ProblemError(422, "validation_error", reason="package_not_available")
        stands.append((stand, package))

    lead = await create_lead(
        db,
        company=company,
        contact=contact,
        origin=origin,
        message=None,
        executive_id=None,
        stands=stands or None,
        hold_minutes=hold_minutes,
        commit=False,
    )

    # AF-06 (`docs/06` §2): al crearse el lead se vincula la conversación.
    conversation_id = payload.get("conversation_id")
    if conversation_id is not None:
        from app.modules.chat.models import Conversation

        conversation = await db.get(Conversation, int(conversation_id))
        if conversation is not None:
            conversation.lead_id = lead.id
            conversation.status = "derivada"

    # 3) Asignación equitativa salvo que la empresa ya tenga propietario (§3).
    executive_id = await assign_lead(
        db, lead, reason="auto", to_executive=company.owner_executive_id
    )

    executive_user = await db.get(User, executive_id) if executive_id else None
    executive_profile = (
        await db.get(ExecutiveProfile, executive_id) if executive_id else None
    )

    # 4) Actividad de sistema, auditoría y notificaciones (paso 8 de AF-01).
    db.add(
        Activity(
            lead_id=lead.id,
            company_id=company.id,
            user_id=None,
            type="sistema",
            summary="Solicitud web recibida",
            occurred_at=utc_now(),
        )
    )
    if executive_id is not None:
        await notify_user(
            db, executive_id, "nuevo_lead_asignado",
            {"lead_id": lead.id, "company_id": company.id},
            dedup_key=f"lead-asignado:{lead.id}",
        )

    # 5) Constancia y correo de confirmación + aviso al ejecutivo (paso 9).
    document = None
    if stands:
        document = await documents_service.create_constancia(
            db,
            lead=lead,
            company=company,
            contact=contact,
            stands=stands,
            executive=executive_user,
            executive_profile=executive_profile,
            hold_minutes=hold_minutes,
        )

    executive_profile_obj: object | None = executive_profile
    # AF-01 (`docs/06` §2): el correo de confirmación con la constancia adjunta
    # solo se encola cuando hay stands; sin stands solo se avisa al ejecutivo.
    if contact.email and document is not None:
        asunto, cuerpo = await _correo_confirmacion(
            db,
            codigo_doc=document.code,
            company=company,
            contact=contact,
            executive_profile=executive_profile_obj,
            executive_user=executive_user,
            hold_minutes=hold_minutes,
        )
        await outbound_service.enqueue(
            db,
            kind="constancia",
            to_address=contact.email,
            subject=asunto,
            body=cuerpo,
            idempotency_key=f"constancia:{lead.id}",
            company_id=company.id,
            contact_id=contact.id,
            lead_id=lead.id,
            document_id=document.id,
        )
    executive_email = (
        getattr(executive_profile, "public_email", None)
        or getattr(executive_user, "email", None)
    )
    if executive_email:
        await outbound_service.enqueue(
            db,
            kind="interno",
            to_address=str(executive_email),
            subject=f"Nueva solicitud web {lead.code}",
            body=(
                f"Empresa: {company.legal_name}\nCorreo: {contact.email or '—'}\n"
                f"WhatsApp: {contact.whatsapp_e164 or '—'}\n"
                f"Stands: {', '.join(stand.code for stand, _ in stands) or 'sin stands'}"
            ),
            idempotency_key=f"aviso-ejecutivo:{lead.id}",
            company_id=company.id,
            contact_id=contact.id,
            lead_id=lead.id,
        )

    code = lead.code
    holds = [stand.hold_expires_at for stand, _ in stands if stand.hold_expires_at is not None]
    latest_hold = max(holds, default=None)
    response = {
        "code": code,
        "lead_id": lead.id,
        "expires_at": latest_hold.isoformat() if latest_hold is not None else None,
        "executive": {
            "full_name": getattr(executive_user, "full_name", None),
            "job_title": getattr(executive_profile, "job_title", None),
            "whatsapp_e164": getattr(executive_profile, "whatsapp_e164", None),
            "public_email": getattr(executive_profile, "public_email", None)
            or getattr(executive_user, "email", None),
        },
        "constancia_url": signed_constancia_url(code) if stands else None,
        "whatsapp_url": _whatsapp_link(executive_profile, code, company),
        "stands": [
            {"code": stand.code, "status": stand.status} for stand, _ in stands
        ],
    }

    if idempotency_key:
        from app.modules.leads.models import IdempotencyKey

        db.add(
            IdempotencyKey(
                key=idempotency_key, response=response, created_at=utc_now()
            )
        )

    try:
        await db.commit()
    except IntegrityError:
        # Otra solicitud con la misma `Idempotency-Key` confirmó primero (AF-01):
        # no se guarda nada y se devuelve la respuesta ya almacenada.
        await db.rollback()
        if not idempotency_key:
            raise
        from app.modules.leads.models import IdempotencyKey

        stored = await db.get(IdempotencyKey, idempotency_key)
        if stored is None:
            raise
        return dict(stored.response)

    # 6) Aviso a n8n (`outbound-ready`); si falla, el envío sale por el tick.
    await outbound_service.notify_outbound_ready(db)
    return response


def _whatsapp_link(profile: object | None, code: str, company: Company) -> str | None:
    digits = getattr(profile, "whatsapp_e164", None)
    if not digits:
        return None
    message = (
        f"Hola, le escribo por mi solicitud {code} "
        f"({company.legal_name}) de la Expo Inmobiliaria y Construcción EMC El Alto 2027."
    )
    return f"https://wa.me/{str(digits).lstrip('+')}?text={quote(message)}"


async def constancia_pdf_by_code(db: AsyncSession, code: str) -> bytes | None:
    """PDF de la constancia de una solicitud (`docs/04` §6.1)."""
    from app.modules.documents import service as documents_service
    from app.modules.documents.models import Document

    lead = (await db.execute(select(Lead).where(Lead.code == code))).scalar_one_or_none()
    if lead is None:
        return None
    document = (
        await db.execute(
            select(Document).where(
                Document.lead_id == lead.id, Document.kind == "constancia"
            )
        )
    ).scalars().first()
    if document is None:
        return None
    return await documents_service.render_pdf(db, document.id)


async def signed_constancia_for_contact(
    db: AsyncSession, code: str, email: str
) -> str | None:
    """Enlace firmado de la constancia para quien tiene el código (`docs/05` §1.1).

    «La constancia se descarga con el código»: si el visitante cierra la página,
    basta el código de la solicitud. Como los códigos son consecutivos
    (`EMC-00001`), además se exige el correo con el que se hizo la solicitud: sin
    él nadie puede descargar la constancia de otra empresa.
    """
    from app.modules.companies.models import Contact
    from app.modules.documents.models import Document

    lead = (
        await db.execute(select(Lead).where(Lead.code == code))
    ).scalar_one_or_none()
    if lead is None or not lead.contact_id:
        return None
    document = (
        await db.execute(
            select(Document).where(
                Document.lead_id == lead.id, Document.kind == "constancia"
            )
        )
    ).scalars().first()
    if document is None:
        return None
    contact = await db.get(Contact, lead.contact_id)
    if contact is None:
        return None
    if (contact.email or "").strip().lower() != (email or "").strip().lower():
        return None
    return signed_constancia_url(code)


async def items_for_leads(
    db: AsyncSession, lead_ids: list[int]
) -> dict[int, list[dict[str, Any]]]:
    """`items` de varias oportunidades en una sola consulta (`docs/04` §6.4).

    Cada línea informa `stand_id`, `stand_code`, `stand_status`,
    `stand_hold_expires_at`, `package_id`, `package_name` y los precios con su
    instantáneo (`docs/04` §1.8).
    """
    if not lead_ids:
        return {}
    rows = (
        await db.execute(
            select(LeadItem, Stand, Package)
            .join(Stand, Stand.id == LeadItem.stand_id)
            .outerjoin(Package, Package.id == LeadItem.package_id)
            .where(LeadItem.lead_id.in_(lead_ids))
            .order_by(LeadItem.id.asc())
        )
    ).all()
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item, stand, package in rows:
        grouped.setdefault(item.lead_id, []).append(
            {
                "stand_id": stand.id,
                "stand_code": stand.code,
                "stand_status": stand.status,
                "stand_hold_expires_at": stand.hold_expires_at,
                "package_id": package.id if package is not None else None,
                "package_name": package.name if package is not None else None,
                "list_price": item.list_price,
                "final_price": item.final_price,
                "discount_pct": item.discount_pct,
                "price_snapshot": item.price_snapshot,
            }
        )
    return grouped


async def items_for_lead(db: AsyncSession, lead_id: int) -> list[dict[str, Any]]:
    """`items` de una oportunidad (`docs/04` §6.4)."""
    return (await items_for_leads(db, [lead_id])).get(lead_id, [])


async def _lead_item_or_404(db: AsyncSession, lead: Lead, stand_id: int) -> LeadItem:
    item = (
        await db.execute(
            select(LeadItem).where(LeadItem.lead_id == lead.id, LeadItem.stand_id == stand_id)
        )
    ).scalar_one_or_none()
    if item is None:
        raise ProblemError(404, "not_found", entity="lead_item")
    return item


async def _package_for_line(
    db: AsyncSession, current_package_id: int | None, data: dict[str, Any]
) -> Package | None:
    """Paquete de la línea: se mantiene, se cambia o se retira (`docs/04` §6.4).

    Si el ejecutivo no informa `package_id`, se conserva el actual; si lo informa
    como nulo, la línea queda con los beneficios básicos del stand (`docs/04` §1.8).
    """
    if "package_id" not in data:
        return await db.get(Package, current_package_id) if current_package_id else None
    package_id = data["package_id"]
    if package_id is None:
        return None
    package = await db.get(Package, package_id)
    if package is None or not package.active:
        raise ProblemError(422, "validation_error", reason="package_not_available")
    return package


async def change_stand(
    db: AsyncSession, user: User, lead_id: int, data: dict[str, Any]
) -> dict[str, Any]:
    """«Cambiar stand» (`docs/04` §6.4): el nuevo queda Reservado y el anterior
    Disponible; el paquete se mantiene o se cambia. El plazo de la negociación en
    curso no se reinicia (`docs/04` §4.2).
    """
    lead = await get_lead_or_404(db, user, lead_id)
    item = await _lead_item_or_404(db, lead, int(data["stand_id"]))
    new_stand = await db.get(Stand, int(data["new_stand_id"]), with_for_update=True)
    if new_stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    package = await _package_for_line(db, item.package_id, data)
    updated, reservation = await change_lead_stand(
        db, lead, item, new_stand,
        package=package, actor_id=user.id, is_admin=user.role == "admin",
        exec_max_pct=await exec_max_discount(db),
        discount_pct=data.get("discount_pct"), final_price=data.get("final_price"),
    )
    return {
        "lead_id": lead.id,
        "item_id": updated.id,
        "stand_id": updated.stand_id,
        "package_id": updated.package_id,
        "list_price": updated.list_price,
        "final_price": updated.final_price,
        "discount_pct": updated.discount_pct,
        "reservation_status": reservation.status,
    }


async def add_stand(
    db: AsyncSession, user: User, lead_id: int, data: dict[str, Any]
) -> dict[str, Any]:
    """«Agregar stand» (`docs/04` §6.4): el stand disponible queda Reservado y entra
    en la negociación en curso con el mismo vencimiento (`docs/04` §4.2).
    """
    lead = await get_lead_or_404(db, user, lead_id)
    stand = await db.get(Stand, int(data["stand_id"]), with_for_update=True)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    package = await _package_for_line(db, None, data)
    item, reservation = await add_lead_stand(
        db, lead, stand,
        package=package, actor_id=user.id, is_admin=user.role == "admin",
        exec_max_pct=await exec_max_discount(db),
        discount_pct=data.get("discount_pct"), final_price=data.get("final_price"),
    )
    return {
        "lead_id": lead.id,
        "item_id": item.id,
        "stand_id": item.stand_id,
        "package_id": item.package_id,
        "list_price": item.list_price,
        "final_price": item.final_price,
        "discount_pct": item.discount_pct,
        "reservation_status": reservation.status,
    }
