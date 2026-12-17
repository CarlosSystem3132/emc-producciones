"""«Cambiar stand» y «Agregar stand» de la oportunidad (`docs/04` §6.4).

El nuevo stand queda Reservado y el anterior Disponible; el paquete se mantiene o
se cambia; el vencimiento de la negociación en curso no se reinicia (`docs/04` §4.2).
"""

from __future__ import annotations

from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company
from app.modules.leads.models import Lead
from app.modules.leads.service import create_lead
from app.modules.reservations.models import Reservation
from app.modules.stands.models import Stand
from tests.conftest import (
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    make_seed_catalog,
    seed_company,
)


async def _lead_with_stand(
    db: AsyncSession, company_id: int, executive_id: int | None, stand_id: int
) -> Lead:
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
    return (await db.execute(select(Reservation).where(Reservation.lead_id == lead_id))).scalar_one()


async def _start_negotiation(
    client: httpx.AsyncClient, db: AsyncSession, lead_id: int
) -> Reservation:
    reservation = await _reservation_of(db, lead_id)
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/reservations/{reservation.id}/start-negotiation", headers=headers
    )
    assert response.status_code == 200
    await db.refresh(reservation)
    return reservation


async def test_cambiar_stand_conserva_el_plazo_de_la_negociacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §4.2: el cambio de stand no reinicia el plazo."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Cambio", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    original = await _start_negotiation(client, db, lead.id)
    plazo = original.negotiation_expires_at
    assert plazo is not None

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/leads/{lead.id}/change-stand",
        json={"stand_id": catalog["stand_a"], "new_stand_id": catalog["stand_b"]},
        headers=headers,
    )
    assert response.status_code == 200

    nuevo = await db.get(Stand, catalog["stand_b"])
    anterior = await db.get(Stand, catalog["stand_a"])
    assert nuevo is not None and nuevo.status == "reservado"
    assert anterior is not None and anterior.status == "disponible"

    reservas = list((await db.execute(select(Reservation))).scalars())
    activa = [r for r in reservas if r.stand_id == catalog["stand_b"]]
    cerrada = [r for r in reservas if r.stand_id == catalog["stand_a"]]
    assert len(activa) == 1 and activa[0].status == "en_negociacion"
    # Mismo vencimiento: no se reinicia el plazo.
    assert activa[0].negotiation_expires_at == plazo
    assert len(cerrada) == 1 and cerrada[0].status == "cancelada"


async def test_cambiar_stand_mantiene_o_cambia_el_paquete(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §6.4: el ejecutivo mantiene o cambia el paquete de la línea."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Paquete", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    await _start_negotiation(client, db, lead.id)
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    # Sin `package_id` se mantiene el actual (aquí, sin paquete).
    cambio = await client.post(
        f"/v1/exec/leads/{lead.id}/change-stand",
        json={"stand_id": catalog["stand_a"], "new_stand_id": catalog["stand_b"]},
        headers=headers,
    )
    assert cambio.status_code == 200
    assert cambio.json()["package_id"] is None

    # Con `package_id` la línea cambia de paquete y el precio se recalcula
    # con el nuevo stand + paquete (`docs/04` §1.8: el paquete incluye el stand).
    con_paquete = await client.post(
        f"/v1/exec/leads/{lead.id}/change-stand",
        json={
            "stand_id": catalog["stand_b"],
            "new_stand_id": catalog["stand_a"],
            "package_id": catalog["package"],
        },
        headers=headers,
    )
    assert con_paquete.status_code == 200
    assert con_paquete.json()["package_id"] == catalog["package"]
    # El paquete sustituye al precio del stand: 2500, no 9 m2 x 100 (`docs/04` §1.8).
    assert Decimal(str(con_paquete.json()["list_price"])) == Decimal("2500")


async def test_agregar_stand_entra_con_el_mismo_vencimiento(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Decisión del propietario: el stand nuevo entra en la negociación en curso."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Agrega", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    original = await _start_negotiation(client, db, lead.id)
    plazo = original.negotiation_expires_at
    assert plazo is not None

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/leads/{lead.id}/add-stand",
        json={"stand_id": catalog["stand_b"], "package_id": catalog["package"]},
        headers=headers,
    )
    assert response.status_code == 200

    nuevo = await db.get(Stand, catalog["stand_b"])
    assert nuevo is not None and nuevo.status == "reservado"

    reservas = list(
        (await db.execute(select(Reservation).where(Reservation.stand_id == catalog["stand_b"])))
        .scalars()
    )
    assert len(reservas) == 1
    assert reservas[0].status == "en_negociacion"
    assert reservas[0].negotiation_expires_at == plazo

    # `items` de la oportunidad reflejan las dos líneas (`docs/04` §6.4).
    detalle = await client.get(f"/v1/exec/leads/{lead.id}", headers=headers)
    assert detalle.status_code == 200
    items = detalle.json()["items"]
    assert [i["stand_id"] for i in items] == [catalog["stand_a"], catalog["stand_b"]]


async def test_agregar_stand_exige_disponible(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §6.4: un stand bloqueado por otro, reservado o vendido no se elige."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Ocupado", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    await _start_negotiation(client, db, lead.id)

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    # El stand de la propia oportunidad ya está Reservado.
    ocupado = await client.post(
        f"/v1/exec/leads/{lead.id}/add-stand",
        json={"stand_id": catalog["stand_a"]},
        headers=headers,
    )
    assert ocupado.status_code == 409
    assert ocupado.json()["detail"] == "conflict"
    assert ocupado.json()["reason"] == "stand_not_available"


async def test_tras_la_venta_no_se_cambian_stands(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §6.4: las acciones solo se permiten en oportunidades abiertas.

    La venta registra el stand como vendido y cierra la oportunidad (`docs/05`
    §2.3); desde ahí ni «Cambiar stand» ni «Agregar stand» están disponibles.
    """
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Vendida", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    reservation = await _start_negotiation(client, db, lead.id)
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    confirmada = await client.post(
        f"/v1/exec/reservations/{reservation.id}/confirm", headers=headers
    )
    assert confirmada.status_code == 200
    venta = await client.post(
        f"/v1/exec/reservations/{reservation.id}/sell",
        json={"total_amount": 900},
        headers=headers,
    )
    assert venta.status_code == 200

    intento = await client.post(
        f"/v1/exec/leads/{lead.id}/change-stand",
        json={"stand_id": catalog["stand_a"], "new_stand_id": catalog["stand_b"]},
        headers=headers,
    )
    assert intento.status_code == 409
    assert intento.json()["detail"] == "conflict"
    assert intento.json()["reason"] == "lead_not_open"


async def test_acciones_solo_en_oportunidades_abiertas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §6.4: no se permite en oportunidades `vendido` ni `descartado`."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Cerrada", owner=seed_users["ejecutivo"])
    lead = await _lead_with_stand(db, company_id, seed_users["ejecutivo"], catalog["stand_a"])
    await _start_negotiation(client, db, lead.id)
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    reserva = await _reservation_of(db, lead.id)
    assert (
        await client.post(
            f"/v1/exec/reservations/{reserva.id}/confirm", headers=headers
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/v1/exec/reservations/{reserva.id}/sell",
            json={"total_amount": 900},
            headers=headers,
        )
    ).status_code == 200

    intento = await client.post(
        f"/v1/exec/leads/{lead.id}/add-stand",
        json={"stand_id": catalog["stand_b"]},
        headers=headers,
    )
    assert intento.status_code == 409
    assert intento.json()["detail"] == "conflict"
    assert intento.json()["reason"] == "lead_not_open"
