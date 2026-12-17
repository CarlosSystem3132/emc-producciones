"""Fase 3 — correo entrante centralizado (`docs/06` AF-03B, `docs/04` §4.3).

Criterios de aceptación que se comprueban aquí (`docs/12`):

- EMC-012: una respuesta correlacionable registra actividad, vincula empresa,
  lead y ejecutivo y notifica al ejecutivo propietario y al administrador.
- EMC-013: una respuesta sin correlación inequívoca queda en `revision` y se
  notifica a administración; la resolución es manual y auditada.
- AF-03B: el ingreso es idempotente por `message_id`, el cuerpo se sana y las
  referencias citadas no correlacionan si el remitente no coincide.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.companies.models import Company, Contact
from app.modules.inbound.models import InboundMessage
from app.modules.leads.models import Activity
from app.modules.leads.service import create_lead
from app.modules.notifications.models import Notification
from app.modules.outbound.models import OutboundMessage
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, EXEC_EMAIL, EXEC_PASSWORD, auth_headers, seed_company

INGEST = "/v1/internal/inbound/ingest"
INBOX = "/v1/admin/inbound"
INTERNAL = {"X-Internal-Key": "clave-interna-de-pruebas"}


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


async def _seed_thread(
    db: AsyncSession, owner: int, *, email: str = "cliente@empresa.com"
) -> tuple[int, int, int]:
    """Empresa con contacto, lead y un envío saliente «enviado» hacia el contacto."""
    company_id = await seed_company(
        db,
        "Empresa del Sur",
        owner=owner,
        contact={"full_name": "Contacto", "email": email, "is_primary": True},
    )
    contacts = (
        await db.execute(select(Contact).where(Contact.company_id == company_id))
    ).scalars().all()
    company = await db.get(Company, company_id)
    assert company is not None
    lead = await create_lead(
        db,
        company=company,
        contact=None,
        executive_id=owner,
        origin="web",
        message="",
        stands=[],
    )
    outbound = OutboundMessage(
        company_id=company_id,
        contact_id=contacts[0].id if contacts else None,
        lead_id=lead.id,
        kind="documento",
        to_address=email,
        subject="Propuesta comercial",
        body="...",
        from_address="ventas@expoinmobiliariayconstruccion.com",
        reply_to="ventas@expoinmobiliariayconstruccion.com",
        status="enviado",
        sent_at=datetime.now(UTC),
        idempotency_key=f"test-outbound:{company_id}",
    )
    db.add(outbound)
    await db.commit()
    return company_id, lead.id, outbound.id


async def _ingest(
    client: httpx.AsyncClient,
    *,
    message_id: str,
    sender: str,
    in_reply_to: str | None = None,
    body: str = "Nos interesa, envíen propuesta.",
) -> dict[str, Any]:
    response = await client.post(
        INGEST,
        json={
            "message_id": message_id,
            "in_reply_to": in_reply_to,
            "from": sender,
            "to": "ventas@expoinmobiliariayconstruccion.com",
            "subject": "Re: Propuesta comercial",
            "body_text": body,
        },
        headers=INTERNAL,
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, Any], response.json())


# ------------------------------- AF-03B: correlación -------------------------------


@pytest.mark.asyncio
async def test_respuesta_correlacionada_notifica_al_ejecutivo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-012: actividad, vínculo a empresa/lead y avisos a ejecutivo y admin."""
    ejecutivo = seed_users["ejecutivo"]
    company_id, lead_id, outbound_id = await _seed_thread(db, ejecutivo)

    result = await _ingest(
        client,
        message_id="<reply-1@empresa.com>",
        sender="cliente@empresa.com",
        in_reply_to=f"<emc-outbound-{outbound_id}@expoinmobiliariayconstruccion.com>",
    )
    assert result["status"] == "correlacionado"
    assert result["company_id"] == company_id
    assert result["lead_id"] == lead_id
    assert result["executive_id"] == ejecutivo

    row = (
        await db.execute(select(InboundMessage).where(InboundMessage.message_id == "<reply-1@empresa.com>"))
    ).scalar_one()
    assert row.status == "correlacionado"

    actividades = (
        await db.execute(select(Activity).where(Activity.company_id == company_id))
    ).scalars().all()
    assert any(item.type == "correo" and item.lead_id == lead_id for item in actividades)

    notificaciones = (
        await db.execute(select(Notification).where(Notification.user_id == ejecutivo))
    ).scalars().all()
    assert any(item.kind == "correo_entrante" for item in notificaciones)

    admins_notificados = (
        await db.execute(select(Notification).where(Notification.kind == "correo_entrante"))
    ).scalars().all()
    assert any(item.user_id == seed_users["admin"] for item in admins_notificados)

    auditoria = (await db.execute(select(AuditLog))).scalars().all()
    assert any(item.action == "correo_entrante_correlacionado" for item in auditoria)


@pytest.mark.asyncio
async def test_correlacion_por_direccion_exacta(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """AF-03B: sin cabeceras útiles, el remitente exacto correlaciona contacto y empresa."""
    company_id, lead_id, _ = await _seed_thread(db, seed_users["ejecutivo"])

    result = await _ingest(
        client,
        message_id="<reply-2@empresa.com>",
        sender="Cliente@Empresa.com",
    )
    assert result["status"] == "correlacionado"
    assert result["company_id"] == company_id
    assert result["lead_id"] == lead_id


@pytest.mark.asyncio
async def test_referencia_citada_sin_coincidencia_no_correlaciona(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Las cabeceras son dato no confiable: citar un envío nuestro no basta."""
    _, _, outbound_id = await _seed_thread(db, seed_users["ejecutivo"])

    result = await _ingest(
        client,
        message_id="<spoof@otra.com>",
        sender="desconocido@otra.com",
        in_reply_to=f"<emc-outbound-{outbound_id}@expoinmobiliariayconstruccion.com>",
    )
    assert result["status"] == "revision"
    assert result["company_id"] is None


# ------------------------------- EMC-013: revisión -------------------------------


@pytest.mark.asyncio
async def test_respuesta_no_correlacionable_queda_en_revision(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    result = await _ingest(
        client,
        message_id="<nuevo@desconocido.com>",
        sender="desconocido@sin-datos.com",
    )
    assert result["status"] == "revision"

    alertas = (
        await db.execute(select(Notification).where(Notification.kind == "correo_entrante_revision"))
    ).scalars().all()
    assert alertas, "administración debe recibir la alerta de revisión"

    bandeja = await client.get(f"{INBOX}?status=revision", headers=headers)
    assert bandeja.status_code == 200
    items = bandeja.json()["items"]
    assert len(items) == 1 and items[0]["from_address"] == "desconocido@sin-datos.com"


@pytest.mark.asyncio
async def test_resolucion_manual_vincula_y_procesa(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-013: «Resolver» vincula empresa/lead, marca `procesado` y audita."""
    company_id, lead_id, _ = await _seed_thread(db, seed_users["ejecutivo"])
    headers = await _admin(client)
    await _ingest(client, message_id="<perdido@otra.com>", sender="perdido@otra.com")

    bandeja = await client.get(f"{INBOX}?status=revision", headers=headers)
    inbound_id = bandeja.json()["items"][0]["id"]

    resolved = await client.post(
        f"{INBOX}/{inbound_id}/resolve",
        json={"company_id": company_id, "lead_id": lead_id},
        headers=headers,
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "procesado"
    assert resolved.json()["company_id"] == company_id

    auditoria = (await db.execute(select(AuditLog))).scalars().all()
    assert any(
        item.action == "correo_entrante_correlacionado" and item.actor_user_id == seed_users["admin"]
        for item in auditoria
    )


@pytest.mark.asyncio
async def test_resolve_rechaza_lead_de_otra_empresa(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    company_a, _, _ = await _seed_thread(db, seed_users["ejecutivo"])
    company_b = await seed_company(db, "Otra Empresa", owner=seed_users["ejecutivo"])
    headers = await _admin(client)
    await _ingest(client, message_id="<confuso@x.com>", sender="confuso@x.com")
    inbound_id = (await client.get(f"{INBOX}?status=revision", headers=headers)).json()["items"][0]["id"]
    company_b_row = await db.get(Company, company_b)
    assert company_b_row is not None
    lead_b = await create_lead(
        db,
        company=company_b_row,
        contact=None,
        executive_id=seed_users["ejecutivo"],
        origin="web",
        message="",
        stands=[],
    )

    rejected = await client.post(
        f"{INBOX}/{inbound_id}/resolve",
        json={"company_id": company_a, "lead_id": lead_b.id},
        headers=headers,
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"] == "lead_company_mismatch"


# ------------------------------- AF-03B: idempotencia y acceso -------------------------------


@pytest.mark.asyncio
async def test_message_id_duplicado_no_repite_efectos(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """AF-03B paso 5: la repetición se responde `duplicado` sin filas ni avisos nuevos."""
    company_id, _, outbound_id = await _seed_thread(db, seed_users["ejecutivo"])
    payload = {
        "message_id": "<dup@empresa.com>",
        "in_reply_to": f"<emc-outbound-{outbound_id}@expoinmobiliariayconstruccion.com>",
        "from": "cliente@empresa.com",
        "to": "ventas@expoinmobiliariayconstruccion.com",
        "subject": "Re: Propuesta comercial",
        "body_text": "Confirmado.",
    }
    first = await client.post(INGEST, json=payload, headers=INTERNAL)
    assert first.json()["status"] == "correlacionado"

    second = await client.post(INGEST, json=payload, headers=INTERNAL)
    assert second.status_code == 200
    assert second.json()["status"] == "duplicado"
    assert second.json()["company_id"] == company_id

    filas = (await db.execute(select(InboundMessage))).scalars().all()
    assert len(filas) == 1
    actividades = (
        await db.execute(select(Activity).where(Activity.company_id == company_id))
    ).scalars().all()
    assert sum(1 for item in actividades if item.type == "correo") == 1


@pytest.mark.asyncio
async def test_ingest_exige_clave_interna(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    response = await client.post(
        INGEST,
        json={
            "message_id": "<sin-clave@x.com>",
            "from": "a@b.com",
            "to": "ventas@expoinmobiliariayconstruccion.com",
            "subject": "x",
            "body_text": "x",
        },
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_bandeja_es_solo_del_admin(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    assert (await client.get(INBOX, headers=headers)).status_code == 403
    denied = await client.post(f"{INBOX}/1/resolve", json={"company_id": 1}, headers=headers)
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_cuerpo_no_confiable_se_sanea(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    await _ingest(
        client,
        message_id="<sucio@x.com>",
        sender="sucio@x.com",
        body="hola\x00\x07 mundo",
    )
    row = (await db.execute(select(InboundMessage))).scalars().one()
    assert "\x00" not in row.body_text and "\x07" not in row.body_text
    assert "hola" in row.body_text
