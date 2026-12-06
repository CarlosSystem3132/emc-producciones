"""Regla de precio (`docs/04` §1.8): paquete individual, descuentos y snapshot."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.companies.models import Company
from app.modules.leads.service import create_lead
from app.modules.packages.models import Package
from app.modules.pricing import service as pricing
from app.modules.stands.models import Stand
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    make_seed_catalog,
    seed_company,
)


async def _lead_for(db: AsyncSession, company_id: int, executive_id: int | None):
    company = await db.get(Company, company_id)
    assert company is not None
    return await create_lead(
        db, company=company, contact=None, origin="web", message=None, executive_id=executive_id
    )


async def test_precio_sin_paquete(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    stand = await db.get(Stand, catalog["stand_a"])
    assert pricing.stand_list_price(stand) == Decimal("900.00")


async def test_paquete_reemplaza_precio_y_no_se_suma(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    stand = await db.get(Stand, catalog["stand_a"])
    package = await db.get(Package, catalog["package"])
    assert pricing.list_price(stand, package) == Decimal("2500")
    assert pricing.list_price(stand, package) != pricing.stand_list_price(stand) + package.price


async def test_paquete_no_aplicable_rechazado(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    stand = await db.get(Stand, catalog["stand_a"])
    package = await db.get(Package, catalog["package"])
    package.applies_to = "exterior"
    await db.commit()
    with pytest.raises(ProblemError):
        pricing.list_price(stand, package)


async def test_tope_de_descuento_para_ejecutivo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """El ejecutivo no puede superar `discount.exec_max_pct`; el administrador sí."""
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Descuento", owner=seed_users["ejecutivo"])
    lead = await _lead_for(db, company_id, seed_users["ejecutivo"])

    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    excede = await client.post(
        f"/v1/exec/stands/{catalog['stand_a']}/reserve",
        json={"lead_id": lead.id, "discount_pct": 10}, headers=exec_headers,
    )
    assert excede.status_code == 403
    assert excede.json()["detail"] == "discount_over_cap"

    # Con tope 0 el descuento solo lo da el administrador.
    admin_headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    admin_ok = await client.post(
        f"/v1/exec/stands/{catalog['stand_a']}/reserve",
        json={"lead_id": lead.id, "discount_pct": 10}, headers=admin_headers,
    )
    assert admin_ok.status_code == 201


async def test_snapshot_de_precio_en_la_reserva(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Snapshot", owner=seed_users["ejecutivo"])
    lead = await _lead_for(db, company_id, seed_users["ejecutivo"])

    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        f"/v1/exec/stands/{catalog['stand_a']}/reserve",
        json={"lead_id": lead.id, "package_id": catalog["package"]}, headers=exec_headers,
    )
    assert response.status_code == 201
    snapshot = response.json()["price_snapshot"]
    assert snapshot["applied_price"] == "2500.00"
    assert snapshot["stand_price"] == "900.00"
    assert snapshot["package_price"] == "2500.00"
    assert snapshot["final_price"] == "2500.00"


async def test_precio_final_editable_por_debajo_del_limite(db: AsyncSession) -> None:
    catalog = await make_seed_catalog(db)
    stand = await db.get(Stand, catalog["stand_a"])
    base, final, discount, snapshot = pricing.resolve_prices(
        stand, None, None, Decimal("810.00"), is_admin=True, exec_max_pct=Decimal("0")
    )
    assert base == Decimal("900.00")
    assert final == Decimal("810.00")
    assert discount == Decimal("10.00")
    assert snapshot["discount_pct"] == "10.00"
