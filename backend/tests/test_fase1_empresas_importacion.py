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


async def test_importa_empresas_y_no_crea_segunda_empresa_para_duplicados(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """El archivo base tiene 5 filas, dos del mismo nombre normalizado.

    `docs/12` §4 y EMC-004: los duplicados nunca generan empresas ni invitaciones
    adicionales; la fila duplicada conserva la empresa existente y su propietario.
    """
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    preview = await client.post(
        "/v1/admin/imports",
        json={"filename": "base-clientes.csv", "rows": CINCO_EMPRESAS},
        headers=headers,
    )
    assert preview.status_code == 201
    body = preview.json()
    assert body["total"] == 5
    assert body["duplicates"] >= 1  # «Urbanizaciones del Sur S.R.L.» vs «Urbanizaciones del Sur S.A.»
    assert body["status"] == "procesando"

    confirm = await client.post(
        f"/v1/admin/imports/{body['id']}/confirm",
        json={"assignment_mode": "equitativa"}, headers=headers,
    )
    assert confirm.status_code == 200, confirm.text
    resumen = confirm.json()
    assert resumen["created"] == 4
    assert len(resumen["conservadas"]) == 1
    assert resumen["rechazadas"] == 0
    assert resumen["import"]["status"] == "aprobada"

    empresas = list((await db.execute(select(Company))).scalars())
    assert len(empresas) == 4
    nombres = {c.legal_name for c in empresas}
    assert "Urbanizaciones del Sur S.R.L." in nombres
    assert "Urbanizaciones del Sur S.A." not in nombres

    # La fila duplicada queda registrada como conservada sobre la empresa existente.
    filas = resumen["rows"]
    conservada = [f for f in filas if f["result"] == "aprobada"][-1]
    assert conservada["outcome"] == "conservada"

    # La fila duplicada no genera una segunda empresa ni un candidato nuevo:
    # conserva la empresa existente (`docs/12` §4, EMC-004).
    candidatos = list((await db.execute(select(DuplicateCandidate))).scalars())
    assert candidatos == []


async def test_importa_cinco_empresas_nuevas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Criterio de salida de Fase 1: 5 empresas importadas (`docs/09`)."""
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    filas = [
        {"legal_name": f"Empresa Base {i}", "country": "Bolivia",
         "contact_email": f"contacto{i}@base.com"}
        for i in range(1, 6)
    ]
    preview = await client.post("/v1/admin/imports", json={"rows": filas}, headers=headers)
    assert preview.status_code == 201
    assert preview.json()["ok"] == 5

    confirm = await client.post(
        f"/v1/admin/imports/{preview.json()['id']}/confirm",
        json={"assignment_mode": "equitativa"}, headers=headers,
    )
    assert confirm.status_code == 200
    assert confirm.json()["created"] == 5

    empresas = list((await db.execute(select(Company))).scalars())
    assert len(empresas) == 5
    assert all(c.origin == "carga_admin" for c in empresas)


async def test_importacion_de_ejecutivo_queda_en_su_cartera(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-002 y EMC-003: el CSV del ejecutivo queda pendiente, sin cartera ni
    correo, hasta que el administrador aprueba sus filas (`docs/12` DEC-05)."""
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    rows = [
        {"legal_name": f"Empresa Ejecutivo {i}", "country": "Bolivia",
         "contact_email": f"ejec{i}@empresa.com"}
        for i in range(1, 4)
    ]
    preview = await client.post("/v1/exec/imports", json={"rows": rows}, headers=headers)
    assert preview.status_code == 201
    assert preview.json()["status"] == "procesando"

    submit = await client.post(
        f"/v1/exec/imports/{preview.json()['id']}/submit", headers=headers
    )
    assert submit.status_code == 200
    assert submit.json()["status"] == "pendiente_aprobacion"
    assert submit.json()["submitted_by_exec_id"] == seed_users["ejecutivo"]

    # Mientras está pendiente no se crea cartera ni se envía ningún correo.
    assert list((await db.execute(select(Company))).scalars()) == []
    assert list((await db.execute(select(OutboundMessage))).scalars()) == []

    admin = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    bandeja = await client.get("/v1/admin/imports/pending", headers=admin)
    assert bandeja.status_code == 200
    pendientes = bandeja.json()["items"]
    assert len(pendientes) == 1
    assert pendientes[0]["submitted_by"]["email"] == EXEC_EMAIL

    filas = submit.json()["rows"]
    aprobadas = await client.post(
        f"/v1/admin/imports/{preview.json()['id']}/approve-batch",
        json={"row_ids": [f["id"] for f in filas]}, headers=admin,
    )
    assert aprobadas.status_code == 200, aprobadas.text
    assert aprobadas.json()["created"] == 3

    empresas = list((await db.execute(select(Company))).scalars())
    assert len(empresas) == 3
    assert all(c.owner_executive_id == seed_users["ejecutivo"] for c in empresas)
    assert all(c.origin == "carga_ejecutivo" for c in empresas)
    assert aprobadas.json()["import"]["status"] == "aprobada"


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
            from_address="ventas@expoinmobiliariayconstruccion.com",
            reply_to="ventas@expoinmobiliariayconstruccion.com",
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
    assert envio is not None
    assert envio.status == "cancelado"


async def test_dimensiones_estado_separadas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Las tres dimensiones se derivan por separado (`docs/03` §0):
    Venta (proceso), Informativo (documentos alcanzados) y Seguimiento (actividades)."""
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)

    await seed_company(db, "Sin Actividad Uno")
    invitada_id = await seed_company(db, "Invitada Uno")
    invitada = await db.get(Company, invitada_id)
    assert invitada is not None
    invitada.invited_at = datetime.now(UTC)
    await db.commit()

    lista = await client.get("/v1/admin/companies", headers=headers)
    items = {i["legal_name"]: i for i in lista.json()["items"]}
    # Sin documentos ni actividades: venta en prospección, informativo vacío.
    sin_actividad = items["Sin Actividad Uno"]
    assert sin_actividad["sale_state"] == "en_prospeccion"
    assert sin_actividad["informative"] == []
    assert sin_actividad["seguimiento"]["activities_count"] == 0
    # `invited_at` enciende el badge informativo «Invitación».
    invitada_row = items["Invitada Uno"]
    assert "invitacion" in invitada_row["informative"]

    filtrada = await client.get(
        "/v1/admin/companies", params={"sale_state": "en_prospeccion"}, headers=headers
    )
    nombres = {i["legal_name"] for i in filtrada.json()["items"]}
    assert {"Sin Actividad Uno", "Invitada Uno"} <= nombres


async def test_importacion_sin_canales_de_contacto_queda_sin_contacto(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/03` §3.2: sin correo, WhatsApp ni teléfono la empresa queda
    «sin_contacto», aunque la fila traiga solo el nombre del contacto."""
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    preview = await client.post(
        "/v1/admin/imports",
        json={"rows": [
            {"legal_name": "Sin Canal Uno", "country": "Bolivia", "contact_name": "Ana"},
            {"legal_name": "Sin Canal Dos", "country": "Bolivia"},
            {"legal_name": "Con Correo", "country": "Bolivia", "contact_email": "a@correo.com"},
            {"legal_name": "Con WhatsApp", "country": "Bolivia", "contact_whatsapp": "+59170000004"},
        ]},
        headers=headers,
    )
    assert preview.status_code == 201, preview.text
    confirm = await client.post(
        f"/v1/admin/imports/{preview.json()['id']}/confirm",
        json={"assignment_mode": "sin_asignar"}, headers=headers,
    )
    assert confirm.status_code == 200, confirm.text

    estados = {
        c.legal_name: c.contact_status
        for c in (await db.execute(select(Company))).scalars()
    }
    assert estados == {
        "Sin Canal Uno": "sin_contacto",
        "Sin Canal Dos": "sin_contacto",
        "Con Correo": "con_contacto",
        "Con WhatsApp": "con_contacto",
    }
