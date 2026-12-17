"""Fase 3 — invitaciones automáticas o manuales (`docs/06` AF-04, `docs/03` §3.8)
y correo N1 con plantilla publicada (`docs/06` AF-02).

Criterios de aceptación que se comprueban aquí (`docs/06` §5):

- AF-04: en modo automático, una empresa nueva con correo recibe una sola
  invitación; ninguna empresa excluida recibe correo; en modo manual no se envía
  nada sin acción.
- AF-02: con plantilla N1 publicada y correo válido, N1 se encola una sola vez.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Contact
from app.modules.leads.service import create_lead
from app.modules.outbound.models import OutboundMessage
from app.modules.settings.models import SenderAccount
from app.modules.stands.models import STAND_BLOQUEADO_TEMPORAL, STAND_DISPONIBLE, Stand
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, EXEC_EMAIL, EXEC_PASSWORD, auth_headers, seed_company

TEMPLATES = "/v1/admin/templates"
INVITE = "/companies/invite"
INTERNAL = {"X-Internal-Key": "clave-interna-de-pruebas"}
INVITATION_BODY = "{{ contacto.saludo }}:\nPlano y disponibilidad: {{ sitio.url }}"
N1_BODY = (
    "{{ contacto.saludo }}: el bloqueo del stand {{ stand.codigo }} venció; "
    "si le interesa, escríbanos o visite {{ sitio.url }}"
)


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


async def _publish(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    *,
    kind: str,
    subject: str,
    body: str,
) -> dict:
    created = await client.post(
        TEMPLATES,
        json={"kind": kind, "name": f"Plantilla {kind}", "channel": "correo_texto"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    version = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/versions",
        json={"subject": subject, "body": body},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    published = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/publish",
        json={"version_id": version.json()["id"]},
        headers=headers,
    )
    assert published.status_code == 200, published.text
    return published.json()


async def _invitation_template(client: httpx.AsyncClient, headers: dict[str, str]) -> dict:
    return await _publish(
        client,
        headers,
        kind="invitacion",
        subject="Invitación a {{ evento.nombre }}",
        body=INVITATION_BODY,
    )


async def _eligible_company(db: AsyncSession, owner: int | None, name: str, email: str) -> int:
    return await seed_company(
        db,
        name,
        owner=owner,
        contact={"full_name": "Contacto", "email": email, "is_primary": True},
    )


# ------------------------------- AF-04: modo manual -------------------------------


@pytest.mark.asyncio
async def test_invitacion_manual_solo_a_elegibles(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await _invitation_template(client, headers)

    eligible = await _eligible_company(db, seed_users["ejecutivo"], "Elegible", "a@elegible.com")
    excluded = await _eligible_company(db, seed_users["ejecutivo"], "Excluida", "b@excluida.com")
    await client.post(
        "/v1/admin/suppression", json={"kind": "email", "value": "b@excluida.com"}, headers=headers
    )
    with_lead = await _eligible_company(db, seed_users["ejecutivo"], "Con Lead", "c@conlead.com")
    company = await db.get(Company, with_lead)
    assert company is not None
    await create_lead(
        db,
        company=company,
        contact=None,
        executive_id=seed_users["ejecutivo"],
        origin="web",
        message="",
        stands=[],
    )

    response = await client.post(
        f"/v1/admin{INVITE}",
        json={"company_ids": [eligible, excluded, with_lead]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["invitadas"] == 1
    motivos = {item["company_id"]: item["motivo"] for item in result["omitidas"]}
    assert motivos == {excluded: "excluida", with_lead: "con_oportunidad"}

    messages = (
        await db.execute(select(OutboundMessage).where(OutboundMessage.kind == "invitacion"))
    ).scalars().all()
    assert len(messages) == 1
    assert messages[0].company_id == eligible
    assert "NO ENVIAR" in messages[0].body  # frase de baja (`docs/06` AF-03 paso 3)


@pytest.mark.asyncio
async def test_invitacion_manual_no_se_duplica(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await _invitation_template(client, headers)
    company_id = await _eligible_company(db, seed_users["ejecutivo"], "Duplicada", "d@d.com")

    first = await client.post(f"/v1/admin{INVITE}", json={"company_ids": [company_id]}, headers=headers)
    assert first.json()["invitadas"] == 1
    second = await client.post(f"/v1/admin{INVITE}", json={"company_ids": [company_id]}, headers=headers)
    assert second.json()["invitadas"] == 0
    assert second.json()["omitidas"] == [{"company_id": company_id, "motivo": "ya_invitada"}]

    count = (
        await db.execute(
            select(OutboundMessage).where(OutboundMessage.idempotency_key == f"invitacion:{company_id}")
        )
    ).scalars().all()
    assert len(count) == 1


@pytest.mark.asyncio
async def test_ejecutivo_solo_invita_su_cartera(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await _invitation_template(client, headers)
    foreign = await _eligible_company(db, None, "De Otro", "e@otro.com")

    response = await client.post(
        f"/v1/exec{INVITE}",
        json={"company_ids": [foreign]},
        headers=await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD),
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "invitadas": 0,
        "omitidas": [{"company_id": foreign, "motivo": "fuera_de_cartera"}],
    }


@pytest.mark.asyncio
async def test_sin_plantilla_publicada_no_se_invita(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    company_id = await _eligible_company(db, seed_users["ejecutivo"], "Sin Plantilla", "f@sp.com")

    response = await client.post(f"/v1/admin{INVITE}", json={"company_ids": [company_id]}, headers=headers)
    assert response.status_code == 422
    assert response.json()["detail"] == "template_not_published"


# ------------------------------ AF-04: modo automático ------------------------------


@pytest.mark.asyncio
async def test_modo_automatico_envia_una_sola_vez(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await _invitation_template(client, headers)
    await client.put("/v1/admin/settings/invitations.mode", json={"value": "automatico"}, headers=headers)

    company_id = await _eligible_company(db, seed_users["ejecutivo"], "Automatica", "g@auto.com")
    row = await db.get(Company, company_id)
    assert row is not None
    row.created_at = datetime.now(UTC) - timedelta(hours=48)  # supera `invitations.wait_hours`
    await db.commit()

    first = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
    assert first.status_code == 200
    # El efecto observable es la cola de envío (`docs/04` §6.5 devuelve contadores
    # de vencimientos y avisos, no de invitaciones).
    tras_primero = (
        await db.execute(
            select(OutboundMessage).where(OutboundMessage.idempotency_key == f"invitacion:{company_id}")
        )
    ).scalars().all()
    assert len(tras_primero) == 1

    second = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
    assert second.status_code == 200

    messages = (
        await db.execute(
            select(OutboundMessage).where(OutboundMessage.idempotency_key == f"invitacion:{company_id}")
        )
    ).scalars().all()
    assert len(messages) == 1


@pytest.mark.asyncio
async def test_modo_manual_no_envia_sin_accion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await _invitation_template(client, headers)
    await _eligible_company(db, seed_users["ejecutivo"], "Manual", "h@manual.com")

    response = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
    assert response.status_code == 200

    messages = (
        await db.execute(select(OutboundMessage).where(OutboundMessage.kind == "invitacion"))
    ).scalars().all()
    assert messages == []


@pytest.mark.asyncio
async def test_envio_exitoso_deja_a_la_empresa_invitada(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """AF-04 y AF-03 paso 4: con el envío exitoso, seguimiento «invitada»."""
    headers = await _admin(client)
    await _invitation_template(client, headers)
    db.add(SenderAccount(email="comercial@emc.test", status="activa", daily_cap=200))
    await db.commit()

    company_id = await _eligible_company(db, seed_users["ejecutivo"], "Enviada", "i@envio.com")
    invited = await client.post(f"/v1/admin{INVITE}", json={"company_ids": [company_id]}, headers=headers)
    assert invited.json()["invitadas"] == 1

    claim = await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)
    assert claim.status_code == 200
    delivered = claim.json()
    assert len(delivered) == 1
    assert delivered[0]["document_id"] is None  # las invitaciones no llevan adjuntos

    result = await client.post(
        f"/v1/internal/outbound/{delivered[0]['id']}/result",
        json={"claim_token": delivered[0]["claim_token"], "status": "enviado"},
        headers=INTERNAL,
    )
    assert result.status_code == 200

    company = await db.get(Company, company_id)
    assert company is not None
    assert company.invited_at is not None

    seguimientos = await client.get("/v1/admin/companies", headers=headers)
    row = next(item for item in seguimientos.json()["items"] if item["id"] == company_id)
    assert row["seguimiento"] == "invitada"


# ----------------------------------- N1 (Fase 3) -----------------------------------


@pytest.mark.asyncio
async def test_n1_se_encola_una_vez_con_plantilla_publicada(
    client: httpx.AsyncClient, db: AsyncSession, seed_catalog: dict[str, int], seed_users: dict[str, int]
) -> None:
    """AF-02: N1 requiere plantilla publicada (Fase 3), correo válido y exclusión."""
    headers = await _admin(client)
    await _publish(
        client,
        headers,
        kind="nutricion",
        subject="Su stand fue liberado, ¿desea retomarlo?",
        body=N1_BODY,
    )

    company_id = await seed_company(
        db,
        "Titular del Bloqueo",
        owner=seed_users["ejecutivo"],
        contact={"full_name": "Ana López", "email": "ana@titular.com", "is_primary": True},
    )
    company = await db.get(Company, company_id)
    assert company is not None
    contact = (
        await db.execute(select(Contact).where(Contact.company_id == company_id))
    ).scalars().first()
    lead = await create_lead(
        db,
        company=company,
        contact=contact,
        executive_id=seed_users["ejecutivo"],
        origin="web",
        message="",
        stands=[],
    )
    stand = await db.get(Stand, seed_catalog["stand_a"])
    assert stand is not None
    stand.status = STAND_BLOQUEADO_TEMPORAL
    stand.hold_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    stand.held_by_lead_id = lead.id
    await db.commit()

    for _ in range(2):
        response = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
        assert response.status_code == 200

    refreshed = await db.get(Stand, stand.id)
    assert refreshed is not None
    assert refreshed.status == STAND_DISPONIBLE

    n1 = (
        await db.execute(
            select(OutboundMessage).where(OutboundMessage.idempotency_key.like(f"N1:{lead.id}:%"))
        )
    ).scalars().all()
    assert len(n1) == 1
    assert n1[0].kind == "nutricion"
    assert n1[0].to_address == "ana@titular.com"
    assert "A-01" in n1[0].body  # `stand.codigo` renderizado de la plantilla
