"""Máquina de estados de stands y bloqueo atómico (`docs/02` §3, `docs/04` §2).

Criterio de salida de Fase 1: 10 intentos simultáneos sobre un stand dan 1 éxito.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ProblemError
from app.modules.companies.models import Company
from app.modules.leads.models import Lead
from app.modules.leads.service import create_lead
from app.modules.notifications.models import Notification
from app.modules.packages.models import Package
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand, StandEvent
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    make_engine,
    make_seed_catalog,
    seed_company,
    seed_user,
)


async def _stand(db: AsyncSession, stand_id: int) -> Stand:
    """Carga un stand que debe existir en el catálogo de la prueba."""
    stand = await db.get(Stand, stand_id)
    assert stand is not None
    return stand


async def _new_lead(
    db: AsyncSession, company_id: int, executive_id: int | None, stand_ids: list[int]
) -> Lead:
    company = await db.get(Company, company_id)
    assert company is not None
    stands: list[tuple[Stand, Package | None]] = [
        (await _stand(db, sid), None) for sid in stand_ids
    ]
    return await create_lead(
        db,
        company=company,
        contact=None,
        origin="web",
        message="prueba",
        executive_id=executive_id,
        stands=stands,
    )


async def test_diez_intentos_simultaneos_dan_un_exito(db: AsyncSession) -> None:
    """10 bloqueos concurrentes sobre el mismo stand → exactamente 1 éxito."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Concurrencia")
    lead = await _new_lead(db, company_id, None, [])

    engine = make_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def intentar() -> bool:
        async with session_factory() as session:
            try:
                await stands_service.hold_stand(
                    session, catalog["stand_a"], lead.id, minutes=30
                )
                await session.commit()  # la transacción la posee el caso de uso
                return True
            except ProblemError:
                return False

    try:
        results = await asyncio.gather(*[intentar() for _ in range(10)])
    finally:
        await engine.dispose()

    assert sum(results) == 1, f"esperado 1 éxito, hubo {sum(results)}"

    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    assert stand.status == "bloqueado_temporal"
    assert stand.held_by_lead_id == lead.id

    eventos = (
        await db.execute(select(StandEvent).where(StandEvent.stand_id == catalog["stand_a"]))
    ).scalars()
    assert len(list(eventos)) == 1


async def test_bloqueo_vencido_se_expone_como_disponible(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Expira")
    lead = await _new_lead(db, company_id, None, [])

    stand = await stands_service.hold_stand(db, catalog["stand_a"], lead.id, minutes=30)
    assert stands_service.public_status(stand) == "bloqueado_temporal"

    stand.hold_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()
    assert stands_service.public_status(stand) == "disponible"


async def test_liberacion_de_bloqueos_vencidos(db: AsyncSession) -> None:
    """El servicio de liberación escribe el evento, encola N1 y avisa al ejecutivo."""
    executive_id = await seed_user(
        db, email="ejec@emcproducciones.com.bo", password=EXEC_PASSWORD,
        role="ejecutivo", whatsapp="+59170000002",
    )
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Liberacion")
    lead = await _new_lead(db, company_id, executive_id, [])

    stand = await stands_service.hold_stand(db, catalog["stand_a"], lead.id, minutes=30)
    stand.hold_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()

    released = await stands_service.release_expired_holds(db)
    assert released == 1

    await db.refresh(stand)
    assert stand.status == "disponible"
    assert stand.held_by_lead_id is None

    eventos = (
        await db.execute(
            select(StandEvent).where(
                StandEvent.stand_id == catalog["stand_a"], StandEvent.reason == "expiracion"
            )
        )
    ).scalars()
    assert len(list(eventos)) == 1

    notificaciones = (await db.execute(select(Notification))).scalars()
    assert any(n.kind == "bloqueo_expirado" for n in notificaciones)


async def test_toma_de_bloqueo_vencido_registra_expiracion(
    db: AsyncSession,
) -> None:
    """Antes del UPDATE se persiste la expiración del titular anterior (`docs/02` §3)."""
    catalog = await make_seed_catalog(db)
    company_a = await seed_company(db, "Titular Anterior")
    company_b = await seed_company(db, "Titular Nuevo")
    lead_a = await _new_lead(db, company_a, None, [])
    lead_b = await _new_lead(db, company_b, None, [])

    stand = await stands_service.hold_stand(db, catalog["stand_a"], lead_a.id, minutes=30)
    stand.hold_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()

    stand_b = await stands_service.hold_stand(db, catalog["stand_a"], lead_b.id, minutes=30)
    assert stand_b.held_by_lead_id == lead_b.id

    eventos = (
        await db.execute(
            select(StandEvent).where(
                StandEvent.stand_id == catalog["stand_a"], StandEvent.reason == "expiracion"
            )
        )
    ).scalars()
    assert len(list(eventos)) == 1


async def test_transicion_invalida_rechazada(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    with pytest.raises(ProblemError) as exc:
        await stands_service.manual_transition(
            db, stand, to_status="vendido", actor_id=1, is_admin=True
        )
    assert exc.value.code in ("invalid_transition",)


async def test_venta_exige_monto_y_comprobante_si_hay_anticipo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Venta", owner=seed_users["ejecutivo"])
    lead = await _new_lead(db, company_id, seed_users["ejecutivo"], [])
    reservation = await stands_service.reserve_stand(
        db, await _stand(db, catalog["stand_a"]), lead,
        executive_id=seed_users["ejecutivo"], package=None,
        discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
    )

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    # Una negociación abierta no se vende sin «Confirmar reserva» (`docs/06` AF-07).
    await db.refresh(reservation)
    assert reservation.status == "en_negociacion"
    sin_confirmar = await client.post(
        f"/v1/exec/reservations/{reservation.id}/sell",
        json={"total_amount": 900}, headers=headers,
    )
    assert sin_confirmar.status_code == 409

    confirmada = await client.post(
        f"/v1/exec/reservations/{reservation.id}/confirm", headers=headers
    )
    assert confirmada.status_code == 200
    await db.refresh(reservation)
    assert reservation.status == "reservado"
    assert reservation.negotiation_expires_at is None

    sin_monto = await client.post(
        f"/v1/exec/reservations/{reservation.id}/sell",
        json={"total_amount": 0}, headers=headers,
    )
    assert sin_monto.status_code == 422

    sin_comprobante = await client.post(
        f"/v1/exec/reservations/{reservation.id}/sell",
        json={"total_amount": 900, "advance_amount": 100}, headers=headers,
    )
    assert sin_comprobante.status_code == 422

    ok = await client.post(
        f"/v1/exec/reservations/{reservation.id}/sell",
        json={"total_amount": 900, "advance_amount": 100, "proof_key": "comprobante-1"},
        headers=headers,
    )
    assert ok.status_code == 200

    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None and stand.status == "vendido"
    await db.refresh(lead)
    assert lead.stage == "vendido"


async def test_liberar_reserva_devuelve_stand_y_etapa(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Liberar", owner=seed_users["ejecutivo"])
    lead = await _new_lead(db, company_id, seed_users["ejecutivo"], [])
    reservation = await stands_service.reserve_stand(
        db, await _stand(db, catalog["stand_a"]), lead,
        executive_id=seed_users["ejecutivo"], package=None,
        discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
    )

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/reservations/{reservation.id}/release",
        json={"reason": "no concretó", "stage": "negociacion"}, headers=headers,
    )
    assert response.status_code == 200

    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None and stand.status == "disponible"
    await db.refresh(lead)
    assert lead.stage == "negociacion"
    await db.refresh(reservation)
    assert reservation.status == "cancelada"


async def test_cancelar_venta_es_solo_admin_y_con_motivo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Cancela", owner=seed_users["ejecutivo"])
    lead = await _new_lead(db, company_id, seed_users["ejecutivo"], [])
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    reservation = await stands_service.reserve_stand(
        db, stand, lead,
        executive_id=seed_users["ejecutivo"], package=None,
        discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
    )
    # La venta se registra desde una reserva confirmada (`docs/06` AF-07).
    await stands_service.confirm_reservation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False,
    )
    await stands_service.sell_reservation(
        db, reservation, stand, lead,
        actor_id=seed_users["ejecutivo"], is_admin=False, total_amount=Decimal("900"),
    )

    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    prohibido = await client.post(
        f"/v1/exec/reservations/{reservation.id}/release",
        json={"reason": "x"}, headers=exec_headers,
    )
    assert prohibido.status_code == 409

    admin_headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = await client.post(
        f"/v1/admin/reservations/{reservation.id}/cancel",
        json={"reason": "pago revertido", "stage": "negociacion"}, headers=admin_headers,
    )
    assert response.status_code == 200

    await db.refresh(stand)
    assert stand.status == "disponible"
    await db.refresh(lead)
    assert lead.stage == "negociacion"

    eventos = (
        await db.execute(
            select(StandEvent).where(
                StandEvent.stand_id == stand.id, StandEvent.reason == "cancelacion_venta"
            )
        )
    ).scalars()
    assert len(list(eventos)) == 1


async def test_inhabilitar_stand_con_reserva_activa(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Disable", owner=seed_users["ejecutivo"])
    lead = await _new_lead(db, company_id, seed_users["ejecutivo"], [])
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    await stands_service.reserve_stand(
        db, stand, lead,
        executive_id=seed_users["ejecutivo"], package=None,
        discount_pct=None, final_price=None, is_admin=False, exec_max_pct=Decimal("0"),
    )

    admin_headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = await client.patch(
        f"/v1/admin/stands/{catalog['stand_a']}", json={"enabled": False}, headers=admin_headers
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "has_active_reservation"


async def test_toda_transicion_escribe_evento_y_auditoria(db: AsyncSession) -> None:
    from app.modules.audit.models import AuditLog

    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Auditoria")
    lead = await _new_lead(db, company_id, None, [])
    await stands_service.hold_stand(db, catalog["stand_a"], lead.id, minutes=30)

    eventos = (await db.execute(select(StandEvent))).scalars()
    auditoria = (
        await db.execute(select(AuditLog).where(AuditLog.entity == "stand"))
    ).scalars()
    assert len(list(eventos)) == 1
    assert len(list(auditoria)) == 1
