"""Fase 3 — asistente «Nuevo documento» (`docs/06` AF-05, `docs/03` §3.7).

Criterios de aceptación que se comprueban aquí (`docs/06` §5):

- AF-05: un ejecutivo genera y envía un documento de una plantilla publicada sin
  aprobación; no puede usar una plantilla en borrador.
- AF-05 (correo): «Enviar por correo» sale por la cola hacia n8n; sin correo
  registrado el botón no envía.
- AF-05 (bloques): editar una cláusula bloqueada → `block_locked`; bloque
  inexistente → `block_unknown`.
- AF-05 (hoja): un cuerpo que no cabe en una hoja → `document_overflow`.
- AF-05 (descuento): un ejecutivo no puede superar el tope de descuento.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outbound.models import OutboundMessage
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    seed_company,
    seed_user,
)

TEMPLATES = "/v1/admin/templates"
DOCUMENTS = "/documents"
BLOCKS = [
    {
        "id": "encabezado",
        "tipo": "texto",
        "contenido": "Propuesta para {{ empresa.razon_social }}",
        "locked": False,
    },
    {
        "id": "inversion",
        "tipo": "texto_formato",
        "contenido": "<p>Inversión: {{ total.final }} {{ moneda }}</p>",
        "locked": False,
    },
]


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


async def _exec(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)


async def _published_template(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    *,
    kind: str = "propuesta",
    body: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    created = await client.post(
        TEMPLATES,
        json={"kind": kind, "name": f"Plantilla {kind}", "channel": "pdf", "layout_ref": "membrete"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    version = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/versions",
        json={"body": body if body is not None else BLOCKS, "variables_used": ["empresa.razon_social"]},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    published = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/publish",
        json={"version_id": version.json()["id"]},
        headers=headers,
    )
    assert published.status_code == 200, published.text
    return cast(dict[str, Any], published.json())


async def _company_with_contact(
    db: AsyncSession, owner: int | None, email: str | None = "gerente@empresa.com"
) -> int:
    contact = {"full_name": "María Quispe", "position": "Gerente", "email": email, "is_primary": True}
    return await seed_company(db, "Constructora Horizonte", owner=owner, contact=contact)


@pytest.mark.asyncio
async def test_vista_previa_de_plantilla_pdf_devuelve_pdf(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    response = await client.post(
        f"{TEMPLATES}/{template['id']}/preview",
        json={"version_id": template["current_version_id"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content.startswith(b"%PDF-")


# ------------------------------- generación (AF-05) -------------------------------


@pytest.mark.asyncio
async def test_ejecutivo_genera_documento_de_plantilla_publicada(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05: sin aprobación por documento; la plantilla publicada ya está aprobada."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    exec_headers = await _exec(client)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=exec_headers,
    )
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["kind"] == "propuesta"
    assert document["status"] == "generado"
    assert document["code"].startswith("P-")
    assert document["data_snapshot"]["lineas"][0]["stand_code"] == "A-01"
    assert "Constructora Horizonte" in document["data_snapshot"]["cuerpo_html"]


@pytest.mark.asyncio
async def test_ejecutivo_no_usa_plantilla_en_borrador(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05: una plantilla en borrador no está disponible para los ejecutivos."""
    headers = await _admin(client)
    draft = await client.post(
        TEMPLATES,
        json={"kind": "propuesta", "name": "Borrador", "channel": "pdf"},
        headers=headers,
    )
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": draft.json()["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "template_not_published"


@pytest.mark.asyncio
async def test_ejecutivo_solo_trabaja_con_su_cartera(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    foreign = await seed_company(db, "Empresa de Otro", owner=None)

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": foreign,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "not_found"


@pytest.mark.asyncio
async def test_la_invitacion_comercial_no_pide_stands(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers, kind="invitacion_comercial")
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={"template_id": template["id"], "company_id": company_id},
        headers=await _exec(client),
    )
    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "invitacion_comercial"


@pytest.mark.asyncio
async def test_propuesta_sin_stands_se_rechaza(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={"template_id": template["id"], "company_id": company_id},
        headers=await _exec(client),
    )
    assert response.status_code == 422
    assert response.json()["reason"] == "lines_required"


# -------------------------------- reglas de bloques --------------------------------


@pytest.mark.asyncio
async def test_editar_bloque_bloqueado_se_rechaza(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (bloques): `block_locked`."""
    headers = await _admin(client)
    body = [
        {
            "id": "clausula_1",
            "tipo": "clausula",
            "contenido": "<p>Cláusula de prueba</p>",
            "locked": True,
        }
    ]
    template = await _published_template(client, headers, kind="contrato", body=body)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
            "edited_blocks": [{"id": "clausula_1", "contenido": "<p>Texto cambiado</p>"}],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "block_locked"


@pytest.mark.asyncio
async def test_bloque_inexistente_se_rechaza(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (bloques): `block_unknown`."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
            "edited_blocks": [{"id": "inexistente", "contenido": "x"}],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "block_unknown"


@pytest.mark.asyncio
async def test_sintaxis_de_plantilla_y_variable_fuera_de_lista_se_rechazan(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """`docs/07` §6.3: se rechaza `{% %}` y toda variable fuera de la lista blanca."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])
    prefix = {
        "template_id": template["id"],
        "company_id": company_id,
        "lines": [{"stand_id": seed_catalog["stand_a"]}],
    }

    syntax = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={**prefix, "edited_blocks": [{"id": "encabezado", "contenido": "{% if x %}"}]},
        headers=await _exec(client),
    )
    assert syntax.status_code == 422
    assert syntax.json()["detail"] == "template_syntax"

    variable = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={**prefix, "edited_blocks": [{"id": "encabezado", "contenido": "{{ secretos.clave }}"}]},
        headers=await _exec(client),
    )
    assert variable.status_code == 422
    assert variable.json()["detail"] == "variable_not_allowed"


@pytest.mark.asyncio
async def test_contrato_con_clausula_vacia_no_se_publica(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/07` §6.5: una cláusula vacía impide aprobar el contrato."""
    headers = await _admin(client)
    body = [{"id": "clausula_1", "tipo": "clausula", "contenido": "   ", "locked": True}]
    template = await client.post(
        TEMPLATES,
        json={"kind": "contrato", "name": "Contrato", "channel": "pdf", "layout_ref": "membrete"},
        headers=headers,
    )
    assert template.status_code == 201, template.text
    version = await client.post(
        f"{TEMPLATES}/{template.json()['id']}/versions",
        json={"body": body},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    response = await client.post(
        f"{TEMPLATES}/{template.json()['id']}/publish",
        json={"version_id": version.json()["id"]},
        headers=headers,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "template_incomplete"
    assert response.json()["reason"] == "clause_empty"


@pytest.mark.asyncio
async def test_cuerpo_que_no_cabe_en_una_hoja_se_rechaza(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (hoja): `document_overflow`."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
            "edited_blocks": [
                {"id": "inversion", "contenido": "<p>" + ("Texto largo. " * 400) + "</p>"}
            ],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "document_overflow"


# --------------------------------- precio y descuento ---------------------------------


@pytest.mark.asyncio
async def test_ejecutivo_no_supera_el_tope_de_descuento(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (descuento): `docs/04` §1.8; `discount.exec_max_pct` es 0 por defecto."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"], "discount_pct": "5"}],
        },
        headers=await _exec(client),
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "discount_over_cap"


@pytest.mark.asyncio
async def test_admin_si_puede_descontar_sobre_el_tope(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"], "discount_pct": "10"}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    total = response.json()["data_snapshot"]["contexto"]["total"]
    assert Decimal(total["descuento"]) == Decimal("90.00")
    assert Decimal(total["final"]) == Decimal("810.00")


@pytest.mark.asyncio
async def test_paquete_reemplaza_el_precio_del_stand(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """`docs/04` §1.8: el paquete incluye el stand y nunca se suman."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])

    response = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"], "package_id": seed_catalog["package"]}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    total = response.json()["data_snapshot"]["contexto"]["total"]
    assert Decimal(total["precio_aplicado"]) == Decimal("2500.00")
    assert Decimal(total["final"]) == Decimal("2500.00")


# ------------------------------------- envío y PDF -------------------------------------


@pytest.mark.asyncio
async def test_enviar_documento_deja_el_mensaje_en_la_cola(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (correo): sale por n8n desde el correo de EMC (cola `documento`)."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])
    created = await client.post(
        f"/v1/exec{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=await _exec(client),
    )
    document_id = created.json()["id"]

    sent = await client.post(
        f"/v1/exec{DOCUMENTS}/{document_id}/send", headers=await _exec(client)
    )
    assert sent.status_code == 200, sent.text

    message = (
        await db.execute(select(OutboundMessage).where(OutboundMessage.document_id == document_id))
    ).scalars().one()
    assert message.kind == "documento"
    assert message.status == "en_cola"
    assert message.to_address == "gerente@empresa.com"
    assert message.reply_to is not None


@pytest.mark.asyncio
async def test_enviar_sin_correo_en_el_contacto_no_envia(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """AF-05 (correo): sin correo registrado el botón no envía."""
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"], email=None)
    created = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=headers,
    )
    response = await client.post(
        f"/v1/admin{DOCUMENTS}/{created.json()['id']}/send", headers=headers
    )
    assert response.status_code == 422
    assert response.json()["reason"] == "no_email"


@pytest.mark.asyncio
async def test_destino_excluido_no_se_envia(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])
    await client.post(
        "/v1/admin/suppression",
        json={"kind": "email", "value": "gerente@empresa.com"},
        headers=headers,
    )
    created = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=headers,
    )
    response = await client.post(
        f"/v1/admin{DOCUMENTS}/{created.json()['id']}/send", headers=headers
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "suppressed"


@pytest.mark.asyncio
async def test_descarga_pdf_y_anulacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])
    created = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=headers,
    )
    document_id = created.json()["id"]

    download = await client.get(f"/v1/admin{DOCUMENTS}/{document_id}/download", headers=headers)
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content.startswith(b"%PDF")

    voided = await client.post(f"/v1/admin{DOCUMENTS}/{document_id}/void", headers=headers)
    assert voided.status_code == 200
    assert voided.json()["status"] == "anulado"

    after = await client.get(f"/v1/admin{DOCUMENTS}/{document_id}/download", headers=headers)
    assert after.status_code == 409
    assert after.json()["reason"] == "document_void"


@pytest.mark.asyncio
async def test_ejecutivo_no_lista_documentos_ajenos(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _published_template(client, headers)
    company_id = await _company_with_contact(db, seed_users["ejecutivo"])
    created = await client.post(
        f"/v1/admin{DOCUMENTS}",
        json={
            "template_id": template["id"],
            "company_id": company_id,
            "lines": [{"stand_id": seed_catalog["stand_a"]}],
        },
        headers=headers,
    )
    document_id = created.json()["id"]

    listed = await client.get(f"/v1/exec{DOCUMENTS}", headers=await _exec(client))
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [document_id]

    # Otro ejecutivo (otra cartera) no ve ni descarga el documento (`docs/04` §5).
    await seed_user(db, email="otro@emc.com", password="clave-otro-123", role="ejecutivo")
    other_headers = await auth_headers(client, "otro@emc.com", "clave-otro-123")
    foreign_list = await client.get(f"/v1/exec{DOCUMENTS}", headers=other_headers)
    assert foreign_list.json()["items"] == []
    foreign_download = await client.get(
        f"/v1/exec{DOCUMENTS}/{document_id}/download", headers=other_headers
    )
    assert foreign_download.status_code == 404

    voided = await client.post(
        f"/v1/admin{DOCUMENTS}/{document_id}/void", headers=await _exec(client)
    )
    assert voided.status_code == 403
