"""Empresas, importación y duplicados (`docs/04` §4, `docs/05` §2.2).

Criterio de salida de Fase 1: 5 empresas importadas.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company
from app.modules.duplicates.models import DuplicateCandidate
from app.modules.outbound.models import OutboundMessage, SuppressionList
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    seed_company,
)

CINCO_EMPRESAS = [
    {"legal_name": "Urbanizaciones del Sur S.R.L.", "country": "Bolivia",
     "contact_email": "contacto1@urbasur.com", "contact_whatsapp": "+591 71111111"},
    {"legal_name": "Constructora Horizonte", "country": "Bolivia",
     "contact_email": "contacto2@horizonte.com"},
    {"legal_name": "Inmobiliaria La Paz", "country": "Bolivia",
     "contact_email": "contacto3@inmobiliariabolivia.com", "contact_whatsapp": "59173333333"},
    {"legal_name": "Maquinaria Pesada Andina", "country": "Perú",
     "contact_email": "ventas@andina.com.pe"},
    {"legal_name": "Urbanizaciones del Sur S.A.", "country": "Bolivia",
     "contact_email": "info@urbanizacionessur.com"},  # mismo nombre normalizado que la primera (`docs/04` §4)
]


async def test_importa_cinco_empresas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """5 empresas importadas con detección de duplicados internos."""
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    preview = await client.post(
        "/v1/admin/imports",
        json={"filename": "base-clientes.xlsx", "rows": CINCO_EMPRESAS},
        headers=headers,
    )
    assert preview.status_code == 201
    body = preview.json()
    assert body["total"] == 5
    assert body["duplicates"] >= 1  # «Urbanizaciones del Sur S.R.L.» vs «Urbanizaciones del Sur S.A.»

    confirm = await client.post(
        f"/v1/admin/imports/{body['id']}/confirm", json={}, headers=headers
    )
    assert confirm.status_code == 200
    assert confirm.json()["created"] == 5

    empresas = (await db.execute(select(Company))).scalars()
    assert len(list(empresas)) == 5

    candidatos = (await db.execute(select(DuplicateCandidate))).scalars()
    assert len(list(candidatos)) >= 1


async def test_importacion_de_ejecutivo_queda_en_su_cartera(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    rows = [
        {"legal_name": f"Empresa Ejecutivo {i}", "country": "Bolivia",
         "contact_email": f"ejec{i}@empresa.com"}
        for i in range(1, 4)
    ]
    preview = await client.post("/v1/exec/imports", json={"rows": rows}, headers=headers)
    assert preview.status_code == 201

    confirm = await client.post(
        f"/v1/exec/imports/{preview.json()['id']}/confirm", json={}, headers=headers
    )
    assert confirm.status_code == 200

    empresas = (await db.execute(select(Company))).scalars()
    assert all(c.owner_executive_id == seed_users["ejecutivo"] for c in empresas)


async def test_importacion_con_fila_invalida(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    rows = [
        {"legal_name": "Empresa Válida", "country": "Bolivia"},
        {"legal_name": "", "country": "Bolivia"},  # error
    ]
    preview = await client.post("/v1/admin/imports", json={"rows": rows}, headers=headers)
    assert preview.json()["errors"] == 1
    assert preview.json()["ok"] == 1


async def test_plantilla_de_importacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """La plantilla expone exactamente las 9 columnas de `docs/03` §3.2, en ese orden.

    El contrato documentado es: empresa, rubro, nombre del contacto, cargo, correo,
    WhatsApp, teléfono, ciudad y país. Se escribe el encabezado literal (y no se
    importa `TEMPLATE_COLUMNS`) para que la prueba siga siendo una comprobación
    independiente de la especificación.
    """
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    response = await client.get("/v1/admin/imports/template", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text == (
        "legal_name,rubro,contact_name,contact_position,contact_email,"
        "contact_whatsapp,contact_phone,city,country\n"
    )


async def test_duplicados_se_resuelven_sin_fusion_automatica(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    await seed_company(db, "Industrias Bolivar S.A.", tax_id="1234567890")

    creada = await client.post(
        "/v1/admin/companies",
        json={"legal_name": "Industrias Bolivar", "country": "Bolivia", "tax_id": "1234567890"},
        headers=headers,
    )
    assert creada.status_code == 201
    assert creada.json()["duplicate_candidates"], "debe avisar duplicado por NIT"

    lista = await client.get("/v1/admin/duplicates", headers=headers)
    candidato = lista.json()["items"][0]
    assert candidato["status"] == "pendiente"

    resolucion = await client.post(
        f"/v1/admin/duplicates/{candidato['id']}/resolve",
        json={"action": "distinto"}, headers=headers,
    )
    assert resolucion.status_code == 200
    assert resolucion.json()["status"] == "distinto"


async def test_no_contactar_entra_a_lista_de_exclusion_y_cancela_envios(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    company_id = await seed_company(
        db, "Empresa No Contactar",
        contact={"full_name": "Ana", "email": "ana@nocontactar.com", "whatsapp_e164": "59179999999"},
    )
    db.add(
        OutboundMessage(
            company_id=company_id, kind="invitacion", to_address="ana@nocontactar.com",
            subject="Invitación", body="...", status="en_cola",
            idempotency_key="test-no-contactar-1",
        )
    )
    await db.commit()

    response = await client.post(
        f"/v1/admin/companies/{company_id}/do-not-contact",
        json={"reason": "solicitud del cliente"}, headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["do_not_contact"] is True

    supresiones = (await db.execute(select(SuppressionList))).scalars()
    valores = {(s.kind, s.value) for s in supresiones}
    assert ("email", "ana@nocontactar.com") in valores
    assert ("dominio", "nocontactar.com") in valores
    assert ("telefono", "59179999999") in valores

    envio = (
        await db.execute(select(OutboundMessage).where(OutboundMessage.company_id == company_id))
    ).scalars().first()
    assert envio.status == "cancelado"


async def test_seguimiento_derivado(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §1.3: sin_seguimiento | invitada | etapa de la oportunidad."""
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    await seed_company(db, "Sin Seguimiento Uno")
    invitada_id = await seed_company(db, "Invitada Uno")
    invitada = await db.get(Company, invitada_id)
    invitada.invited_at = datetime.now(UTC)
    await db.commit()

    lista = await client.get("/v1/admin/companies", headers=headers)
    items = {i["legal_name"]: i["seguimiento"] for i in lista.json()["items"]}
    assert items["Sin Seguimiento Uno"] == "sin_seguimiento"
    assert items["Invitada Uno"] == "invitada"

    filtrada = await client.get(
        "/v1/admin/companies", params={"seguimiento": "invitada"}, headers=headers
    )
    assert [i["legal_name"] for i in filtrada.json()["items"]] == ["Invitada Uno"]
