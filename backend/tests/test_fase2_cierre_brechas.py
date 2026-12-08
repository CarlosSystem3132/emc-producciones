"""Cierre de brechas de Fase 2 (`docs/03` §2, §3.1, §3.12, §4.1; `docs/06` AF-02, AF-03).

Cubre los defectos corregidos en la revisión de código: exclusión por teléfono,
freno de la cuenta de envío, avisos al ejecutivo y al administrador, salud del
`tick`, notificaciones, tablero, recuperación de contraseña y rubros.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_refresh_token
from app.modules.companies.models import Company, Contact
from app.modules.leads.models import Lead
from app.modules.notifications.models import Notification
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage, SuppressionList
from app.modules.settings.models import SenderAccount
from app.modules.users.models import ROLE_EJECUTIVO
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    seed_company,
    seed_user,
)

INTERNAL_HEADERS = {"X-Internal-Key": "clave-interna-de-pruebas"}


async def make_sender_account(db: AsyncSession, *, daily_cap: int | None = None) -> SenderAccount:
    account = SenderAccount(
        email="emc@local.test", status="activa", daily_cap=daily_cap, n8n_credential="local"
    )
    db.add(account)
    await db.commit()
    return account


async def make_contact(db: AsyncSession, company_id: int, *, email: str, phone: str) -> Contact:
    contact = Contact(
        company_id=company_id, full_name="Cliente", email=email,
        whatsapp_e164=phone, is_primary=True, email_valid=True,
    )
    db.add(contact)
    await db.commit()
    return contact


# ---------------------------------------------------------------------------
# Exclusión (`docs/06` AF-09) y freno de la cuenta (`docs/06` AF-03 paso 5)
# ---------------------------------------------------------------------------


async def test_supresion_por_telefono_bloquea_el_envio(db: AsyncSession) -> None:
    """Un teléfono en la lista de exclusión impide el envío (defecto corregido)."""
    await make_sender_account(db)
    company_id = await seed_company(db, "Empresa Teléfono")
    contact = await make_contact(db, company_id, email="cliente@correo.com", phone="+59171234567")
    db.add(
        SuppressionList(kind="telefono", value="59171234567", reason="no_contactar", source="manual")
    )
    await outbound_service.enqueue(
        db, kind="invitacion", to_address="cliente@correo.com", subject="A", body="B",
        idempotency_key="invitacion:1", company_id=company_id, contact_id=contact.id,
    )
    await db.commit()

    delivered = await outbound_service.claim(db, limit=10)

    assert delivered == []
    message = (await db.execute(select(OutboundMessage))).scalars().one()
    assert message.status == "omitido"


async def test_correo_excluido_sigue_siendo_omitido(db: AsyncSession) -> None:
    await make_sender_account(db)
    db.add(SuppressionList(kind="email", value="bloqueado@correo.com", reason="baja", source="manual"))
    await outbound_service.enqueue(
        db, kind="invitacion", to_address="bloqueado@correo.com", subject="A", body="B",
        idempotency_key="invitacion:2",
    )
    await db.commit()

    assert await outbound_service.claim(db, limit=10) == []
    message = (await db.execute(select(OutboundMessage))).scalars().one()
    assert message.status == "omitido"


async def test_cinco_fallos_pausan_la_cuenta_y_avisan_al_admin(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Freno de la cuenta (`docs/06` AF-03 paso 5) con aviso al administrador."""
    account = await make_sender_account(db)
    for index in range(5):
        await outbound_service.enqueue(
            db, kind="documento", to_address=f"c{index}@correo.com", subject="A", body="B",
            idempotency_key=f"doc:{index}",
        )
    await db.commit()
    delivered = await outbound_service.claim(db, limit=10)
    assert len(delivered) == 5

    for item in delivered:
        message = await db.get(OutboundMessage, item["id"])
        assert message is not None
        message.attempts = outbound_service.MAX_ATTEMPTS  # ya reintentado antes del fallo
        await outbound_service.report_result(
            db, message_id=item["id"], claim_token=item["claim_token"], status="fallido", error="smtp"
        )

    refreshed = await db.get(SenderAccount, account.id)
    assert refreshed is not None
    assert refreshed.status == "pausada"

    alerts = (
        await db.execute(
            select(Notification).where(Notification.kind == "cuenta_envio_pausada")
        )
    ).scalars().all()
    assert alerts, "el administrador debe recibir el aviso de freno"
    assert all(row.user_id == seed_users["admin"] for row in alerts)


async def test_fallo_definitivo_avisa_al_ejecutivo(db: AsyncSession, seed_users: dict[str, int]) -> None:
    await make_sender_account(db)
    company_id = await seed_company(db, "Empresa Aviso", owner=seed_users["ejecutivo"])
    lead = Lead(
        code="EMC-00001", company_id=company_id, executive_id=seed_users["ejecutivo"],
        stage="nuevo", origin="web", last_activity_at=datetime.now(UTC),
    )
    db.add(lead)
    await db.commit()
    await outbound_service.enqueue(
        db, kind="documento", to_address="c@correo.com", subject="A", body="B",
        idempotency_key="doc:aviso", company_id=company_id, lead_id=lead.id,
    )
    await db.commit()
    delivered = await outbound_service.claim(db, limit=10)
    assert len(delivered) == 1

    message = await db.get(OutboundMessage, delivered[0]["id"])
    assert message is not None
    message.attempts = outbound_service.MAX_ATTEMPTS
    await outbound_service.report_result(
        db,
        message_id=delivered[0]["id"],
        claim_token=delivered[0]["claim_token"],
        status="fallido",
        error="smtp",
    )

    alerts = (
        await db.execute(select(Notification).where(Notification.kind == "envio_fallido"))
    ).scalars().all()
    assert [row.user_id for row in alerts] == [seed_users["ejecutivo"]]


# ---------------------------------------------------------------------------
# Salud del `tick`, alertas al administrador e inicio (`docs/03` §3.1 y §4.1`)
# ---------------------------------------------------------------------------


async def test_tick_reporta_salud_y_alerta_al_admin(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Sin latido ni cuentas de envío, `tick` informa `error` y crea alerta de sistema."""
    response = await client.post("/v1/internal/tick", headers=INTERNAL_HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["health"] == "error"

    alerts = (
        await db.execute(select(Notification).where(Notification.kind == "alerta_sistema"))
    ).scalars().all()
    assert alerts, "las fallas de salud se avisan al administrador"
    assert all(row.user_id == seed_users["admin"] for row in alerts)


async def test_alerta_de_lead_sin_primer_contacto_llega_al_admin(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    from app.modules.internal import router as internal_router

    company_id = await seed_company(db, "Empresa Tardía", owner=seed_users["ejecutivo"])
    lead = Lead(
        code="EMC-00002", company_id=company_id, executive_id=seed_users["ejecutivo"],
        stage="nuevo", origin="web",
        last_activity_at=datetime.now(UTC) - timedelta(hours=6),
    )
    db.add(lead)
    await db.commit()

    created = await internal_router._alert_leads_without_first_contact(db)

    assert created >= 2  # ejecutivo + administrador
    kinds = {
        row.kind: row.user_id
        for row in (await db.execute(select(Notification))).scalars().all()
        if row.kind == "lead_sin_primer_contacto"
    }
    assert seed_users["ejecutivo"] in kinds.values()
    assert seed_users["admin"] in kinds.values()


async def test_notificaciones_solo_son_del_propietario(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    other = await seed_user(db, email="otro@emc.com", password="otra-clave-123", role=ROLE_EJECUTIVO)
    db.add(
        Notification(
            user_id=seed_users["ejecutivo"], kind="nuevo_lead_asignado", payload={"lead": "EMC-00001"}
        )
    )
    db.add(Notification(user_id=other, kind="nuevo_lead_asignado", payload={"lead": "EMC-00002"}))
    await db.commit()

    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    page = (await client.get("/v1/exec/notifications", headers=headers)).json()
    assert [row["kind"] for row in page["items"]] == ["nuevo_lead_asignado"]
    mine = page["items"][0]["id"]

    read = await client.post(f"/v1/exec/notifications/{mine}/read", headers=headers)
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    foreign = (await db.execute(select(Notification).where(Notification.user_id == other))).scalars().one()
    denied = await client.post(f"/v1/exec/notifications/{foreign.id}/read", headers=headers)
    assert denied.status_code == 404


async def test_tablero_y_alertas_del_admin(
    client: httpx.AsyncClient,
    db: AsyncSession,
    seed_users: dict[str, int],
    seed_catalog: dict[str, int],
) -> None:
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    dashboard = (await client.get("/v1/admin/dashboard", headers=headers)).json()
    assert dashboard["occupancy"]["total"] == 2
    assert dashboard["occupancy"]["by_status"]["disponible"] == 2
    assert dashboard["funnel"] == {}
    assert [row["full_name"] for row in dashboard["load_by_executive"]] == ["Usuario de prueba"]

    alerts = (await client.get("/v1/admin/alerts", headers=headers)).json()
    assert alerts["count"] == 0
    assert alerts["items"] == []


async def test_inicio_del_ejecutivo(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    home = (await client.get("/v1/exec/home", headers=headers)).json()
    assert home["cards"]["active"] == 0
    assert home["today"] == []
    assert home["alerts"]["count"] == 0


async def test_health_automation_responde_error_sin_latido(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/automation")
    assert response.status_code == 503
    assert response.json() == {"status": "error"}


# ---------------------------------------------------------------------------
# Recuperación de contraseña (`docs/03` §2) y rubros (`docs/03` §3.12)
# ---------------------------------------------------------------------------


async def test_recuperar_contrasena_es_neutra(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    unknown = await client.post("/v1/auth/password/forgot", json={"email": "nadie@emc.com"})
    assert unknown.status_code == 202
    assert (await db.execute(select(OutboundMessage))).scalars().all() == []

    known = await client.post(
        "/v1/auth/password/forgot", json={"email": ADMIN_EMAIL}
    )
    assert known.status_code == 202
    assert known.json() == {"status": "ok"}
    messages = (await db.execute(select(OutboundMessage))).scalars().all()
    assert len(messages) == 1
    assert messages[0].to_address == "admin@emcproducciones.com.bo"


async def test_restablecer_contrasena(
    client: httpx.AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.auth import service as auth_service

    await seed_user(db, email="cambio@emc.com", password="clave-original-123", role=ROLE_EJECUTIVO)
    monkeypatch.setattr(
        auth_service,
        "generate_refresh_token",
        lambda: ("token-fijo-de-prueba", hash_refresh_token("token-fijo-de-prueba")),
    )

    forgot = await client.post("/v1/auth/password/forgot", json={"email": "cambio@emc.com"})
    assert forgot.status_code == 202

    wrong = await client.post(
        "/v1/auth/password/reset",
        json={"token": "token-incorrecto-xxx", "new_password": "clave-nueva-123"},
    )
    assert wrong.status_code == 400

    ok = await client.post(
        "/v1/auth/password/reset",
        json={"token": "token-fijo-de-prueba", "new_password": "clave-nueva-123"},
    )
    assert ok.status_code == 200

    login_old = await client.post(
        "/v1/auth/login", json={"email": "cambio@emc.com", "password": "clave-original-123"}
    )
    assert login_old.status_code == 401
    login_new = await client.post(
        "/v1/auth/login", json={"email": "cambio@emc.com", "password": "clave-nueva-123"}
    )
    assert login_new.status_code == 200


async def test_rubros_se_editan_y_desactivan(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    created = await client.post("/v1/admin/rubros", json={"name": "Construcción"}, headers=headers)
    assert created.status_code == 201
    rubro_id = created.json()["id"]

    updated = await client.patch(
        f"/v1/admin/rubros/{rubro_id}", json={"name": "Construcción pesada", "priority": 2}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Construcción pesada"
    assert updated.json()["priority"] == 2

    disabled = await client.patch(f"/v1/admin/rubros/{rubro_id}", json={"active": False}, headers=headers)
    assert disabled.status_code == 200
    assert disabled.json()["active"] is False


async def test_solicitud_idempotente_repite_respuesta(
    client: httpx.AsyncClient, db: AsyncSession, seed_catalog: dict[str, int]
) -> None:
    """La misma `Idempotency-Key` devuelve la respuesta almacenada (`docs/06` AF-01)."""
    payload = {
        "empresa": "Empresa Idempotente",
        "correo": "idem@correo.com",
        "rubro": "Otro",
        "pais": "Bolivia",
        "whatsapp": "+59170000002",
    }
    headers = {"Idempotency-Key": "clave-unica-1"}
    first = await client.post("/v1/public/requests", json=payload, headers=headers)
    assert first.status_code == 201, first.text
    second = await client.post("/v1/public/requests", json=payload, headers=headers)
    assert second.status_code == 201
    assert second.json() == first.json()
    assert len((await db.execute(select(Lead))).scalars().all()) == 1
    assert len((await db.execute(select(Company))).scalars().all()) == 1
