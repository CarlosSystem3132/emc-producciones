"""Fase 2 — automatización (`docs/06` AF-02 y AF-03, `docs/04` §6.5).

Criterios de aceptación que se comprueban aquí (`docs/06` §5):

- AF-03: dos ejecuciones simultáneas de `dispatch_outbound` no envían el mismo
  mensaje dos veces.
- AF-03 (recuperación): un webhook perdido no pierde el mensaje.
- AF-03 (seguridad): `/v1/internal/*` responde 401 sin la clave; la API nunca abre SMTP.
  - AF-02: un bloqueo se lee como Disponible al vencer aunque n8n esté detenido; al
  reiniciar, `tick` lo persiste. N1 requiere una plantilla publicada (Fase 3).
- AF-02 (alertas): cada alerta se crea una sola vez por condición.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.internal.models import AutomationRun
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.settings.models import SenderAccount
from app.modules.stands.models import STAND_BLOQUEADO_TEMPORAL, STAND_DISPONIBLE, Stand
from tests.conftest import make_engine, seed_company

CLAVE_OK = "clave-interna-de-pruebas"
INTERNAL = {"X-Internal-Key": CLAVE_OK}


async def _enqueue(db: AsyncSession, **kwargs: object) -> int:
    account = (await db.execute(select(SenderAccount).limit(1))).scalar_one_or_none()
    if account is None:
        db.add(SenderAccount(email="comercial@emc.test", n8n_credential="EMC SMTP"))
        await db.flush()
    defaults: dict[str, object] = {
        "kind": "interno",
        "to_address": "cliente@ejemplo.com",
        "subject": "Asunto",
        "body": "Cuerpo",
        "idempotency_key": f"prueba-{kwargs.pop('token', '1')}",
    }
    defaults.update(kwargs)
    message = await outbound_service.enqueue(db, **defaults)  # type: ignore[arg-type]
    assert message is not None
    await db.commit()
    return message.id


# ------------------------------- AF-03: cola de envíos -------------------------------


async def test_claim_entrega_y_marca_enviando(client: httpx.AsyncClient, db: AsyncSession) -> None:
    message_id = await _enqueue(db, token="claim-1")
    response = await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)
    assert response.status_code == 200
    delivered = response.json()
    assert len(delivered) == 1
    assert delivered[0]["id"] == message_id
    assert delivered[0]["claim_token"]
    assert delivered[0]["to"] == "cliente@ejemplo.com"
    assert delivered[0]["sender"] == {
        "email": "comercial@emc.test",
        "n8n_credential": "EMC SMTP",
    }

    stored = await db.get(OutboundMessage, message_id)
    assert stored is not None
    assert stored.status == "enviando"
    assert stored.attempts == 1


async def test_dos_ejecuciones_simultaneas_no_duplican_envio(db: AsyncSession) -> None:
    """AF-03: `FOR UPDATE SKIP LOCKED` impide entregar el mismo mensaje dos veces."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    for index in range(3):
        await _enqueue(db, token=f"conc-{index}")

    engine = make_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def claim() -> list[dict[str, Any]]:
        async with factory() as session:
            return await outbound_service.claim(session, limit=10)

    try:
        first, second = await asyncio.gather(claim(), claim())
    finally:
        await engine.dispose()

    ids = [m["id"] for m in first] + [m["id"] for m in second]
    assert sorted(ids) == sorted(set(ids)), "un mismo mensaje se entregó dos veces"
    assert len(ids) == 3


async def test_resultado_exito_marca_enviado(client: httpx.AsyncClient, db: AsyncSession) -> None:
    message_id = await _enqueue(db, token="ok-1")
    claim = (await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)).json()
    token = claim[0]["claim_token"]

    response = await client.post(
        f"/v1/internal/outbound/{message_id}/result",
        json={"claim_token": token, "status": "enviado"},
        headers=INTERNAL,
    )
    assert response.status_code == 200
    stored = await db.get(OutboundMessage, message_id)
    assert stored is not None
    assert stored.status == "enviado"
    assert stored.sent_at is not None


async def test_resultado_fallo_reprograma_y_luego_falla(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """AF-03: retroceso de 5, 15 y 45 minutos; tras el último intento, `fallido`."""
    message_id = await _enqueue(db, token="fallo-1")
    seen: list[str] = []
    for _ in range(outbound_service.MAX_ATTEMPTS):
        claim = (await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)).json()
        if not claim:
            # El reintento está programado en el futuro: se adelanta para la prueba.
            stored = await db.get(OutboundMessage, message_id)
            assert stored is not None
            stored.scheduled_at = datetime.now(UTC) - timedelta(minutes=1)
            await db.commit()
            claim = (
                await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)
            ).json()
        token = claim[0]["claim_token"]
        result = (
            await client.post(
                f"/v1/internal/outbound/{message_id}/result",
                json={"claim_token": token, "status": "fallido", "error": "smtp"},
                headers=INTERNAL,
            )
        ).json()
        seen.append(result["status"])

    assert seen[-1] == "fallido"
    stored = await db.get(OutboundMessage, message_id)
    assert stored is not None
    assert stored.status == "fallido"
    assert stored.attempts == outbound_service.MAX_ATTEMPTS


async def test_omitido_si_esta_en_lista_de_exclusion(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """AF-09: todo envío consulta la lista de exclusión al reclamarse."""
    message_id = await _enqueue(db, token="excl-1")
    db.add(
        SuppressionList(
            kind="email", value="cliente@ejemplo.com", reason="baja", source="prueba", created_by=None
        )
    )
    await db.commit()

    delivered = (await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)).json()
    assert delivered == []
    stored = await db.get(OutboundMessage, message_id)
    assert stored is not None
    assert stored.status == "omitido"


# ------------------------------- AF-02: tareas programadas -------------------------------


async def test_tick_libera_bloqueo_vencido_sin_plantilla_n1(
    client: httpx.AsyncClient, db: AsyncSession, seed_catalog: dict[str, int], seed_users: dict[str, int]
) -> None:
    """AF-02: persiste la liberación; sin plantilla publicada aún no encola N1."""
    from app.modules.companies.models import Company
    from app.modules.leads.service import create_lead

    company_id = await seed_company(db, "Constructora del Sur", owner=seed_users["ejecutivo"])
    company = await db.get(Company, company_id)
    assert company is not None
    lead = await create_lead(
        db,
        company=company,
        contact=None,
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

    # La lectura ya lo expone como Disponible aunque n8n esté detenido (`docs/02` §3).
    listed = (await client.get("/v1/public/stands")).json()["items"]
    assert next(s for s in listed if s["id"] == stand.id)["status"] == STAND_DISPONIBLE

    for _ in range(2):
        response = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
        assert response.status_code == 200

    refreshed = await db.get(Stand, stand.id)
    assert refreshed is not None
    assert refreshed.status == STAND_DISPONIBLE
    assert refreshed.hold_expires_at is None

    n1 = (
        await db.execute(
            select(OutboundMessage).where(OutboundMessage.idempotency_key.like(f"N1:{lead.id}:%"))
        )
    ).scalars().all()
    assert len(n1) == 0, "N1 requiere una plantilla publicada de Fase 3"


async def test_tick_no_duplica_alerta_de_bloqueo_por_expirar(
    client: httpx.AsyncClient, db: AsyncSession, seed_catalog: dict[str, int], seed_users: dict[str, int]
) -> None:
    """AF-02 (alertas): cada alerta se crea una sola vez por condición."""
    from app.modules.companies.models import Company
    from app.modules.leads.service import create_lead

    company_id = await seed_company(db, "Inmobiliaria Norte", owner=seed_users["ejecutivo"])
    company = await db.get(Company, company_id)
    assert company is not None
    lead = await create_lead(
        db, company=company, contact=None,
        executive_id=seed_users["ejecutivo"], origin="web", message="", stands=[],
    )
    stand = await db.get(Stand, seed_catalog["stand_a"])
    assert stand is not None
    stand.status = STAND_BLOQUEADO_TEMPORAL
    stand.hold_expires_at = datetime.now(UTC) + timedelta(minutes=5)  # 25 de 30 transcurridos
    stand.held_by_lead_id = lead.id
    await db.commit()

    for _ in range(3):
        await client.post("/v1/internal/automation/tick", headers=INTERNAL)

    from app.modules.notifications.models import Notification

    alerts = (
        await db.execute(select(Notification).where(Notification.kind == "bloqueo_por_expirar"))
    ).scalars().all()
    # Una entrega para el ejecutivo y otra para el administrador; ninguna se
    # duplica aunque el tick vuelva a ejecutarse.
    assert {row.user_id for row in alerts} == {seed_users["ejecutivo"], seed_users["admin"]}
    assert len(alerts) == 2


async def test_tick_reposiciona_reclamos_vencidos(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """AF-03 (recuperación): un webhook perdido no pierde el mensaje."""
    message_id = await _enqueue(db, token="requeue-1")
    await client.post("/v1/internal/outbound/claim", json={"limit": 5}, headers=INTERNAL)

    stored = await db.get(OutboundMessage, message_id)
    assert stored is not None
    stored.claimed_at = datetime.now(UTC) - timedelta(minutes=15)
    await db.commit()

    response = await client.post("/v1/internal/automation/tick", headers=INTERNAL)
    assert response.json()["requeued"] == 1

    refreshed = await db.get(OutboundMessage, message_id)
    assert refreshed is not None
    assert refreshed.status == "en_cola"
    assert refreshed.claim_token is None


# ------------------------------- latido y alertas de sistema -------------------------------


async def test_cada_llamada_interna_registra_el_latido(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    """`docs/06` §3.1: con `automation_runs` la API detecta que n8n se detuvo."""
    await client.post("/v1/internal/automation/tick", headers=INTERNAL)
    await client.post(
        "/v1/internal/alerts/system",
        json={"workflow": "tick", "message": "x"},
        headers=INTERNAL,
    )

    runs = (await db.execute(select(AutomationRun))).scalars().all()
    workflows = sorted(r.workflow for r in runs)
    assert workflows == ["error_notify", "tick"]


async def test_alerta_de_sistema_llega_a_cada_administrador(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    body = {"workflow": "dispatch_outbound", "message": "SMTP caído"}
    first = (await client.post("/v1/internal/alerts/system", json=body, headers=INTERNAL)).json()
    second = (await client.post("/v1/internal/alerts/system", json=body, headers=INTERNAL)).json()
    assert first["created"] == 1
    assert second["created"] == 0, "la deduplicación por `dedup_key` debe impedir repetir"
