"""Oportunidades, etapas de seguimiento y asignación equitativa (`docs/04` §3, §5)."""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assignment.models import AssignmentHistory
from app.modules.assignment.service import assign_lead, choose_executive, mark_for_reassignment
from app.modules.companies.models import Company
from app.modules.leads.models import Lead
from app.modules.leads.service import create_lead
from app.modules.notifications.models import Notification
from tests.conftest import (
    ADMIN_EMAIL,
    auth_headers,
    make_seed_catalog,
    seed_company,
    seed_user,
)

PASSWORD = "MiPassSegura123!"


async def _lead(db: AsyncSession, company_id: int, executive_id: int | None) -> Lead:
    company = await db.get(Company, company_id)
    assert company is not None
    return await create_lead(
        db, company=company, contact=None, origin="web", message=None, executive_id=executive_id
    )


async def test_asignacion_equitativa(db: AsyncSession) -> None:
    """Menor carga primero; el reparto alterna entre dos ejecutivos."""
    exec_a = await seed_user(
        db, email="reparto-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000021",
    )
    exec_b = await seed_user(
        db, email="reparto-b@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000022",
    )

    asignados = []
    for index in range(4):
        company_id = await seed_company(db, f"Empresa Reparto {index}")
        lead = await _lead(db, company_id, None)
        chosen = await choose_executive(db)
        await assign_lead(db, lead, to_executive=chosen)
        await db.commit()
        asignados.append(chosen)

    assert set(asignados) == {exec_a, exec_b}
    assert asignados.count(exec_a) == 2
    assert asignados.count(exec_b) == 2

    historia = (await db.execute(select(AssignmentHistory))).scalars()
    assert len(list(historia)) == 4


async def test_asignacion_registra_propietario_de_empresa(db: AsyncSession) -> None:
    exec_a = await seed_user(
        db, email="dueno-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000023",
    )
    company_id = await seed_company(db, "Empresa Sin Dueño")
    lead = await _lead(db, company_id, None)
    await assign_lead(db, lead)
    await db.commit()

    company = await db.get(Company, company_id)
    assert company is not None
    assert company.owner_executive_id == exec_a
    assert lead.executive_id == exec_a


async def test_ejecutivo_bloqueado_marca_oportunidades(db: AsyncSession) -> None:
    """`docs/04` §3.6: se marcan para reasignar y se alerta al administrador."""
    exec_a = await seed_user(
        db, email="bloqueado-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000024",
    )
    await seed_user(db, email=ADMIN_EMAIL, password=PASSWORD, role="admin")
    company_id = await seed_company(db, "Empresa Bloqueo", owner=exec_a)
    lead = await _lead(db, company_id, exec_a)

    marcadas = await mark_for_reassignment(db, exec_a, by_user=None)
    assert marcadas == 1

    await db.refresh(lead)
    assert lead.executive_id is None

    alertas = (await db.execute(select(Notification))).scalars()
    assert any(n.kind == "reasignacion_pendiente" for n in alertas)


async def test_etapas_se_avanzan_sin_saltos(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    exec_a = await seed_user(
        db, email="etapas-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000025",
    )
    company_id = await seed_company(db, "Empresa Etapas", owner=exec_a)
    lead = await _lead(db, company_id, exec_a)

    headers = await auth_headers(client, "etapas-a@emcproducciones.com.bo", PASSWORD)

    salto = await client.post(
        f"/v1/exec/leads/{lead.id}/stage", json={"stage": "negociacion"}, headers=headers
    )
    assert salto.status_code == 422
    assert salto.json()["detail"] == "invalid_stage"

    contacto = await client.post(
        f"/v1/exec/leads/{lead.id}/first-contact", headers=headers
    )
    assert contacto.status_code == 200
    assert contacto.json()["stage"] == "contactado"

    for stage in ("interesado", "propuesta_enviada", "negociacion"):
        response = await client.post(
            f"/v1/exec/leads/{lead.id}/stage", json={"stage": stage}, headers=headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["stage"] == stage


async def test_descartar_pide_motivo_y_libera_bloqueos(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    from app.modules.stands.service import hold_stand

    exec_a = await seed_user(
        db, email="descarte-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000026",
    )
    catalog = await make_seed_catalog(db)
    company_id = await seed_company(db, "Empresa Descarte", owner=exec_a)
    lead = await _lead(db, company_id, exec_a)
    stand = await hold_stand(db, catalog["stand_a"], lead.id, minutes=30)

    headers = await auth_headers(client, "descarte-a@emcproducciones.com.bo", PASSWORD)
    response = await client.post(
        f"/v1/exec/leads/{lead.id}/discard",
        json={"reason": "no tiene presupuesto"}, headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["stage"] == "descartado"
    assert response.json()["discard_reason"] == "no tiene presupuesto"

    await db.refresh(stand)
    assert stand.status == "disponible"


async def test_actividades_y_proxima_accion(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    exec_a = await seed_user(
        db, email="actividad-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000027",
    )
    company_id = await seed_company(db, "Empresa Actividad", owner=exec_a)
    lead = await _lead(db, company_id, exec_a)

    headers = await auth_headers(client, "actividad-a@emcproducciones.com.bo", PASSWORD)
    response = await client.post(
        f"/v1/exec/leads/{lead.id}/activities",
        json={"type": "llamada", "summary": "Llamada inicial", "next_action_at": "2027-01-10T10:00:00Z"},
        headers=headers,
    )
    assert response.status_code == 201

    detalle = await client.get(f"/v1/exec/leads/{lead.id}", headers=headers)
    assert detalle.json()["next_action_at"] is not None

    historial = await client.get(f"/v1/exec/leads/{lead.id}/activities", headers=headers)
    assert len(historial.json()["items"]) == 1


async def test_reasignacion_manual_por_admin(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    exec_a = await seed_user(
        db, email="manual-a@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000028",
    )
    exec_b = await seed_user(
        db, email="manual-b@emcproducciones.com.bo", password=PASSWORD,
        role="ejecutivo", whatsapp="+59170000029",
    )
    company_id = await seed_company(db, "Empresa Reasignar", owner=exec_a)
    lead = await _lead(db, company_id, exec_a)
    await seed_user(db, email=ADMIN_EMAIL, password=PASSWORD, role="admin")

    headers = await auth_headers(client, ADMIN_EMAIL, PASSWORD)
    response = await client.post(
        f"/v1/admin/leads/{lead.id}/reassign",
        json={"executive_id": exec_b}, headers=headers,
    )
    assert response.status_code == 200

    await db.refresh(lead)
    assert lead.executive_id == exec_b

    historia = (
        await db.execute(select(AssignmentHistory).where(AssignmentHistory.lead_id == lead.id))
    ).scalars()
    eventos = list(historia)
    assert eventos[-1].reason == "manual"
    assert eventos[-1].to_executive == exec_b


async def test_venta_directa_completa(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """`docs/05` §3.7: lead en Vendido, stands a Vendido y todo auditado."""
    catalog = await make_seed_catalog(db)
    await seed_user(db, email=ADMIN_EMAIL, password=PASSWORD, role="admin")
    headers = await auth_headers(client, ADMIN_EMAIL, PASSWORD)

    response = await client.post(
        "/v1/admin/reservations/direct-sale",
        json={
            "company": {"legal_name": "Cliente Directo S.A.", "country": "Bolivia"},
            "items": [
                {"stand_id": catalog["stand_a"], "package_id": catalog["package"]},
                {"stand_id": catalog["stand_b"]},
            ],
            "total_amount": 3400,
            "advance_amount": 500,
            "proof_key": "comprobante-directo",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["lead"]["stage"] == "vendido"
    assert sorted(body["stands"]) == sorted([catalog["stand_a"], catalog["stand_b"]])

    from app.modules.audit.models import AuditLog
    from app.modules.stands.models import Stand

    for stand_id in (catalog["stand_a"], catalog["stand_b"]):
        stand = await db.get(Stand, stand_id)
        assert stand is not None and stand.status == "vendido"

    auditoria = (
        await db.execute(select(AuditLog).where(AuditLog.action == "venta_directa_registrada"))
    ).scalars()
    assert len(list(auditoria)) == 1


async def test_venta_directa_falla_si_un_stand_no_esta_disponible(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """Si un stand dejó de estar disponible, no se registra nada (`docs/05` §3.7)."""
    catalog = await make_seed_catalog(db)
    await seed_user(db, email=ADMIN_EMAIL, password=PASSWORD, role="admin")
    headers = await auth_headers(client, ADMIN_EMAIL, PASSWORD)

    first = await client.post(
        "/v1/admin/reservations/direct-sale",
        json={
            "company": {"legal_name": "Cliente Uno", "country": "Bolivia"},
            "items": [{"stand_id": catalog["stand_a"]}],
        },
        headers=headers,
    )
    assert first.status_code == 201

    second = await client.post(
        "/v1/admin/reservations/direct-sale",
        json={
            "company": {"legal_name": "Cliente Dos", "country": "Bolivia"},
            "items": [
                {"stand_id": catalog["stand_b"]},
                {"stand_id": catalog["stand_a"]},  # ya vendido
            ],
        },
        headers=headers,
    )
    assert second.status_code == 409

    from app.modules.stands.models import Stand

    stand_b = await db.get(Stand, catalog["stand_b"])
    assert stand_b is not None and stand_b.status == "disponible", "no debe quedar registrado nada"
