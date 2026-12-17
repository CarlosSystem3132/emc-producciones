"""Permisos entre ejecutivos (`docs/04` §5).

Criterio de salida de Fase 1: el filtro por propietario se aplica en la capa de
repositorio y cada recurso tiene su prueba negativa.
"""

from __future__ import annotations

from decimal import Decimal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company
from app.modules.leads.service import create_lead
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand
from tests.conftest import (
    ADMIN_EMAIL,
    auth_headers,
    make_seed_catalog,
    seed_company,
    seed_user,
)

PASSWORD = "MiPassSegura123!"


async def _escenario(db: AsyncSession) -> dict[str, int]:
    """Dos ejecutivos con una empresa, una oportunidad y una reserva cada uno."""
    exec_a = await seed_user(
        db, email="ejecutivo-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000011",
    )
    exec_b = await seed_user(
        db, email="ejecutivo-b@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000012",
    )
    catalog = await make_seed_catalog(db)

    company_a = await seed_company(db, "Cartera Uno", owner=exec_a)
    company_b = await seed_company(db, "Cartera Dos", owner=exec_b)
    company_a_row = await db.get(Company, company_a)
    company_b_row = await db.get(Company, company_b)
    assert company_a_row is not None
    assert company_b_row is not None

    lead_a = await create_lead(
        db,
        company=company_a_row,
        contact=None, origin="web", message=None, executive_id=exec_a,
    )
    lead_b = await create_lead(
        db,
        company=company_b_row,
        contact=None, origin="web", message=None, executive_id=exec_b,
    )
    stand = await db.get(Stand, catalog["stand_a"])
    assert stand is not None
    reservation_a = await stands_service.reserve_stand(
        db, stand, lead_a,
        executive_id=exec_a, package=None, discount_pct=None, final_price=None,
        is_admin=False, exec_max_pct=Decimal("0"),
    )
    stand_b = await db.get(Stand, catalog["stand_b"])
    assert stand_b is not None
    await stands_service.reserve_stand(
        db, stand_b, lead_b,
        executive_id=exec_b, package=None, discount_pct=None, final_price=None,
        is_admin=False, exec_max_pct=Decimal("0"),
    )
    return {
        "exec_a": exec_a, "exec_b": exec_b, "company_a": company_a, "company_b": company_b,
        "lead_a": lead_a.id, "lead_b": lead_b.id, "reservation_a": reservation_a.id,
    }


async def _headers(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    return await auth_headers(client, email, PASSWORD)


async def test_ejecutivo_no_ve_empresa_ajena(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    esc = await _escenario(db)
    headers_a = await _headers(client, "ejecutivo-a@emcproducciones.com.bo")

    lista = await client.get("/v1/exec/companies", headers=headers_a)
    ids = [i["id"] for i in lista.json()["items"]]
    assert esc["company_a"] in ids
    assert esc["company_b"] not in ids

    ajena = await client.patch(
        f"/v1/exec/companies/{esc['company_b']}", json={"city": "Santa Cruz"}, headers=headers_a
    )
    assert ajena.status_code == 404


async def test_ejecutivo_no_ve_oportunidad_ajena(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    esc = await _escenario(db)
    headers_b = await _headers(client, "ejecutivo-b@emcproducciones.com.bo")

    lista = await client.get("/v1/exec/leads", headers=headers_b)
    ids = [i["id"] for i in lista.json()["items"]]
    assert esc["lead_b"] in ids
    assert esc["lead_a"] not in ids

    ajena = await client.get(f"/v1/exec/leads/{esc['lead_a']}", headers=headers_b)
    assert ajena.status_code == 404


async def test_ejecutivo_no_toca_reserva_ajena(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    esc = await _escenario(db)
    headers_b = await _headers(client, "ejecutivo-b@emcproducciones.com.bo")

    venta = await client.post(
        f"/v1/exec/reservations/{esc['reservation_a']}/sell",
        json={"total_amount": 900}, headers=headers_b,
    )
    assert venta.status_code == 404

    liberacion = await client.post(
        f"/v1/exec/reservations/{esc['reservation_a']}/release",
        json={"reason": "x"}, headers=headers_b,
    )
    assert liberacion.status_code == 404


async def test_ejecutivo_no_administra_inventario_ni_ajustes(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    esc = await _escenario(db)
    headers_a = await _headers(client, "ejecutivo-a@emcproducciones.com.bo")

    prohibidos = [
        ("POST", "/v1/admin/stands", {"code": "X-99", "zone_id": 1, "type": "interior",
                                      "price_per_m2": 10}),
        ("PATCH", f"/v1/admin/stands/{1}", {"price_per_m2": 1}),
        ("POST", "/v1/admin/packages", {"name": "P", "price": 1}),
        ("PUT", "/v1/admin/settings/hold.minutes", {"value": 5}),
        ("GET", "/v1/admin/audit", None),
        ("POST", "/v1/admin/users", {"email": "x@y.com", "full_name": "X", "role": "admin"}),
        ("POST", "/v1/admin/reservations/direct-sale",
         {"company_id": esc["company_a"], "items": [{"stand_id": 1}]}),
    ]
    for method, path, body in prohibidos:
        response = await client.request(method, path, json=body, headers=headers_a)
        assert response.status_code == 403, f"{method} {path} devolvió {response.status_code}"


async def test_admin_ve_todo(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    esc = await _escenario(db)
    await seed_user(db, email=ADMIN_EMAIL, password=PASSWORD, role="admin")
    headers = await auth_headers(client, ADMIN_EMAIL, PASSWORD)

    empresas = await client.get("/v1/admin/companies", headers=headers)
    ids = {i["id"] for i in empresas.json()["items"]}
    assert {esc["company_a"], esc["company_b"]} <= ids

    leads = await client.get("/v1/admin/leads", headers=headers)
    lead_ids = {i["id"] for i in leads.json()["items"]}
    assert {esc["lead_a"], esc["lead_b"]} <= lead_ids
