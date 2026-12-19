"""Respaldo manual de datos comerciales (`docs/03` §3.12 y §4.5; `docs/09` §17).

El administrador descarga todo; el ejecutivo solo su cartera. Sin respaldos
automáticos: esta descarga es el respaldo acordado con el dueño.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import Any

import httpx
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.reservations.models import Reservation
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    make_seed_catalog,
    seed_company,
    seed_lead,
)


async def _seed_sale(
    db: AsyncSession, *, executive_id: int | None, company_id: int, stand_id: int
) -> Reservation:
    lead = await seed_lead(db, company_id, executive_id=executive_id)
    reservation = Reservation(
        lead_id=lead.id,
        stand_id=stand_id,
        executive_id=executive_id,
        status="vendido",
        reserved_at=datetime.now(UTC),
        sold_at=datetime.now(UTC),
        total_amount=1000,
        advance_amount=200,
    )
    db.add(reservation)
    await db.commit()
    return reservation


def _sheet_rows(content: bytes) -> dict[str, list[list[Any]]]:
    workbook = load_workbook(BytesIO(content))
    return {
        sheet.title: list(sheet.iter_rows(values_only=True))
        for sheet in workbook.worksheets
    }


async def test_admin_descarga_todo_el_respaldo(
    db: AsyncSession, client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    mine = await seed_company(db, "Empresa Cartera", owner=seed_users["ejecutivo"])
    other = await seed_company(db, "Empresa Otra")
    await _seed_sale(
        db, executive_id=seed_users["ejecutivo"], company_id=mine, stand_id=catalog["stand_a"]
    )
    await _seed_sale(db, executive_id=None, company_id=other, stand_id=catalog["stand_b"])

    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = await client.get("/v1/admin/backup", headers=headers)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "respaldo-emc-" in response.headers["content-disposition"]

    sheets = _sheet_rows(response.content)
    assert set(sheets) == {
        "resumen", "empresas", "contactos", "oportunidades", "reservas", "ventas",
    }
    # Cabeceras de seguridad (`docs/04` §8) en toda respuesta.
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    # La descarga queda auditada (`docs/04` §8).
    entries = (
        await db.execute(select(AuditLog).where(AuditLog.action == "respaldo_descargado"))
    ).scalars().all()
    assert len(entries) == 1
    assert entries[0].actor_user_id == seed_users["admin"]
    empresas = sheets["empresas"][1:]  # sin encabezado
    assert sorted(row[1] for row in empresas) == ["Empresa Cartera", "Empresa Otra"]
    assert len(sheets["ventas"]) - 1 == 2
    assert len(sheets["oportunidades"]) - 1 == 2


async def test_ejecutivo_descarga_solo_su_cartera(
    db: AsyncSession, client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    catalog = await make_seed_catalog(db)
    mine = await seed_company(db, "Mía", owner=seed_users["ejecutivo"])
    foreign = await seed_company(db, "De otro ejecutivo")
    await _seed_sale(
        db, executive_id=seed_users["ejecutivo"], company_id=mine, stand_id=catalog["stand_a"]
    )
    await _seed_sale(db, executive_id=None, company_id=foreign, stand_id=catalog["stand_b"])

    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.get("/v1/exec/backup", headers=headers)

    assert response.status_code == 200, response.text
    assert "mis-datos-emc-" in response.headers["content-disposition"]

    sheets = _sheet_rows(response.content)
    empresas = sheets["empresas"][1:]
    assert [row[1] for row in empresas] == ["Mía"]
    # Ni la oportunidad ni la venta ajenas aparecen.
    assert all(row[1] == "Mía" for row in sheets["oportunidades"][1:])
    assert len(sheets["ventas"]) - 1 == 1
    assert len(sheets["reservas"]) - 1 == 1


async def test_ejecutivo_no_alcanza_el_respaldo_del_admin(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.get("/v1/admin/backup", headers=headers)
    assert response.status_code == 403


async def test_respaldo_exige_sesion(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/admin/backup")
    assert response.status_code == 401
    response = await client.get("/v1/exec/backup")
    assert response.status_code == 401
