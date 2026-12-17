"""Negociación, confirmación, extensión y vencimiento de reservas (`docs/04` §2 y §4.2).

Cubre los escenarios de aceptación EMC-007, EMC-008, EMC-009, EMC-017, EMC-018 y
EMC-020 de `docs/12`, y la exigencia de `negotiation.minutes` configurado
(`docs/12` DEC-01, `docs/08` §11.3).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.companies.models import Company
from app.modules.leads.models import Lead
from app.modules.leads.service import create_lead
from app.modules.notifications.models import Notification
from app.modules.reservations.models import Reservation, ReservationExtension
from app.modules.settings.service import put_setting
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand, StandEvent
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    make_seed_catalog,
    seed_company,
)


async def _lead_with_hold(
    db: AsyncSession, company_id: int, executive_id: int | None, stand_id: int
) -> Lead:
    """Oportunidad con el stand bloqueado, como el formulario público (AF-01)."""
    company = await db.get(Company, company_id)
    assert company is not None
    stand = await db.get(Stand, stand_id)
    assert stand is not None
    return await create_lead(
        db,
        company=company,
        contact=None,
        origin="web",
        message="prueba",
        executive_id=executive_id,
        stands=[(stand, None)],
    )


async def _reservation_of(db: AsyncSession, lead_id: int) -> Reservation:
    reservation = (
        await db.execute(select(Reservation).where(Reservation.lead_id == lead_id))
    ).scalar_one()
    return reservation


async def test_bloqueo_web_crea_reserva_bloqueo_temporal(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """El formulario público crea la reserva `bloqueo_temporal` con su plazo (AF-07)."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Bloqueo", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])

    reservation = await _reservation_of(db, lead.id)
    assert reservation.status == "bloqueo_temporal"
    assert reservation.initial_hold_expires_at is not None
    assert reservation.negotiation_expires_at is None

    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None and stand.status == "bloqueado_temporal"


async def test_iniciar_negociacion_detiene_el_bloqueo_y_abre_el_plazo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-007: «Iniciar negociación» detiene el reloj inicial y abre el configurado."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Negociacion", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/reservations/{reservation.id}/start-negotiation", headers=headers
    )
    assert response.status_code == 200

    await db.refresh(reservation)
    assert reservation.status == "en_negociacion"
    assert reservation.negotiation_started_at is not None
    assert reservation.negotiation_expires_at is not None
    # Plazo configurado por el administrador: `negotiation.minutes` = 30 (DEC-01).
    delta = reservation.negotiation_expires_at - reservation.negotiation_started_at
    assert abs(delta - timedelta(minutes=30)) < timedelta(seconds=5)

    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    assert stand.status == "reservado"
    assert stand.hold_expires_at is None

    await db.refresh(lead)
    assert lead.stage == "negociacion"

    eventos = (
        await db.execute(
            select(StandEvent).where(
                StandEvent.stand_id == stand.id, StandEvent.reason == "negociacion"
            )
        )
    ).scalars()
    assert len(list(eventos)) == 1


async def test_sin_plazo_configurado_no_se_inicia_la_negociacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """DEC-01 y `docs/08` §11.3: sin `negotiation.minutes` no se permite negociar."""
    await put_setting(db, "negotiation.minutes", None, updated_by=None)
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Sin Plazo", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/reservations/{reservation.id}/start-negotiation", headers=headers
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "configuration_missing"

    # Tampoco la reserva directa.
    otro = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_b"])
    stand_b = await db.get(Stand, catalog["stand_b"])
    assert stand_b is not None
    with pytest.raises(Exception) as excinfo:
        await stands_service.reserve_stand(
            db, stand_b, otro,
            executive_id=seed_users["ejecutivo"], package=None,
            discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
        )
    assert getattr(excinfo.value, "code", "") == "configuration_missing"

    await db.refresh(reservation)
    assert reservation.status == "bloqueo_temporal"


async def test_confirmar_reserva_detiene_el_vencimiento(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-020: la reserva confirmada deja de vencer por temporizador."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Confirma", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    await stands_service.start_negotiation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False,
    )

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/reservations/{reservation.id}/confirm", headers=headers
    )
    assert response.status_code == 200

    await db.refresh(reservation)
    assert reservation.status == "reservado"
    assert reservation.negotiation_expires_at is None
    await db.refresh(lead)
    assert lead.stage == "reservado"

    # El temporizador ya no actúa sobre esta reserva.
    expired = await stands_service.expire_negotiations(db)
    assert expired == 0
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None and stand.status == "reservado"


async def test_vencimiento_de_negociacion_libera_el_stand_y_conserva_el_lead(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-008 y EMC-009: al vencer, stand disponible, reserva `expirada`, lead en CRM."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Vence", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    await stands_service.start_negotiation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False,
    )

    # Se adelanta el vencimiento para simular el paso del tiempo.
    await db.refresh(reservation)
    reservation.negotiation_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()

    response = await client.post("/v1/internal/automation/tick", headers={
        "X-Internal-Key": "clave-interna-de-pruebas",
    })
    assert response.status_code == 200
    assert response.json()["negotiations_expired"] == 1

    await db.refresh(stand)
    assert stand.status == "disponible"
    await db.refresh(reservation)
    assert reservation.status == "expirada"
    assert reservation.expired_at is not None

    # El lead y la empresa permanecen en CRM y no se descartan (EMC-009).
    await db.refresh(lead)
    assert lead.stage != "descartado"
    empresa = await db.get(Company, company_id)
    assert empresa is not None and empresa.status != "descartada"

    eventos = (
        await db.execute(
            select(StandEvent).where(
                StandEvent.stand_id == stand.id, StandEvent.reason == "expiracion"
            )
        )
    ).scalars()
    assert len(list(eventos)) == 1

    auditoria = (
        await db.execute(
            select(AuditLog).where(AuditLog.action == "negociacion_expirada")
        )
    ).scalars()
    assert len(list(auditoria)) == 1


async def test_aviso_de_negociacion_se_envia_una_sola_vez(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/05` §2.7: «negociación por vencer» avisa una sola vez por negociación."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Aviso", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    await stands_service.start_negotiation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False,
    )
    await db.refresh(reservation)
    # Dentro de la ventana de aviso (`negotiation.warning_minutes` = 10).
    reservation.negotiation_expires_at = datetime.now(UTC) + timedelta(minutes=5)
    await db.commit()

    internal = {"X-Internal-Key": "clave-interna-de-pruebas"}
    primero = await client.post("/v1/internal/automation/tick", headers=internal)
    assert primero.status_code == 200
    assert primero.json()["warnings_created"] >= 1

    avisos = list(
        (await db.execute(select(Notification).where(Notification.kind == "negociacion_por_vencer")))
        .scalars()
    )
    assert avisos, "debe avisar al ejecutivo y/o al administrador"

    segundo = await client.post("/v1/internal/automation/tick", headers=internal)
    assert segundo.status_code == 200
    de_nuevo = list(
        (await db.execute(select(Notification).where(Notification.kind == "negociacion_por_vencer")))
        .scalars()
    )
    assert len(de_nuevo) == len(avisos), "el aviso no se repite"


async def test_ejecutivo_no_puede_extender_y_el_administrador_si(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-017 y EMC-018: la extensión es solo administrativa, con motivo y auditoría."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Extiende", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _reservation_of(db, lead.id)
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    await stands_service.start_negotiation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False,
    )
    await db.refresh(reservation)
    original = reservation.negotiation_expires_at
    assert original is not None

    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    prohibido = await client.post(
        f"/v1/exec/reservations/{reservation.id}/extend-negotiation",
        json={"reason": "más tiempo", "new_expires_at": "2027-04-20T12:00:00+00:00"},
        headers=exec_headers,
    )
    assert prohibido.status_code in (403, 404)

    admin_headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    nuevo = (original + timedelta(hours=2)).isoformat()
    permitido = await client.post(
        f"/v1/admin/reservations/{reservation.id}/extend-negotiation",
        json={"reason": "cliente pidió más tiempo", "new_expires_at": nuevo},
        headers=admin_headers,
    )
    assert permitido.status_code == 200

    await db.refresh(reservation)
    assert reservation.negotiation_expires_at is not None
    assert reservation.negotiation_expires_at > original

    extensiones = list(
        (await db.execute(select(ReservationExtension))).scalars()
    )
    assert len(extensiones) == 1
    assert extensiones[0].reason == "cliente pidió más tiempo"
    assert extensiones[0].actor_user_id == seed_users["admin"]

    auditoria = list(
        (await db.execute(select(AuditLog).where(AuditLog.action == "negociacion_extendida")))
        .scalars()
    )
    assert len(auditoria) == 1


async def test_reserva_directa_inicia_negociacion(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/05` §2.4: la reserva directa inicia negociación con el plazo configurado."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Directa", owner=seed_users["ejecutivo"])
    lead = await _lead_with_hold(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    stand = await db.get(Stand, catalog["stand_b"])
    assert stand is not None

    reservation = await stands_service.reserve_stand(
        db, stand, lead,
        executive_id=seed_users["ejecutivo"], package=None,
        discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
    )
    assert reservation.status == "en_negociacion"
    assert reservation.negotiation_expires_at is not None
    await db.refresh(lead)
    assert lead.stage == "negociacion"
    await db.refresh(stand)
    assert stand.status == "reservado"
