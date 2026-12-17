"""API interna de n8n (`docs/04` §6.5 y §8).

Criterio de salida de Fase 0: `/v1/internal/*` rechaza sin `X-Internal-Key`.
`daily` (Fase 5, `docs/06` AF-02) crea la alerta «Sin actividad» y limpia tokens
vencidos y sesiones de chat antiguas. Sin alerta de respaldo: el respaldo es
manual desde el panel (`docs/09` §17).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.chat.models import Conversation
from app.modules.notifications.models import Notification
from tests.conftest import seed_company, seed_lead

CLAVE_OK = "clave-interna-de-pruebas"
CLAVE_MALA = "clave-incorrecta"
INTERNAL_HEADERS = {"X-Internal-Key": CLAVE_OK}

RUTAS: list[tuple[str, str, dict[str, object] | None]] = [
    ("POST", "/v1/internal/outbound/claim", {"limit": 5}),
    ("GET", "/v1/internal/documents/1/pdf?claim_token=abc", None),
    ("POST", "/v1/internal/outbound/7/result", {"claim_token": "abc", "status": "enviado"}),
    ("POST", "/v1/internal/automation/tick", None),
    ("POST", "/v1/internal/automation/daily", None),
    ("POST", "/v1/internal/alerts/system", {"workflow": "tick", "message": "aviso"}),
]


async def _call(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return await client.request(
        method, path, json=None if method == "GET" else (body or {}), headers=headers
    )


async def _daily(client: httpx.AsyncClient) -> dict[str, Any]:
    response = await _call(client, "POST", "/v1/internal/automation/daily", None, INTERNAL_HEADERS)
    assert response.status_code == 200, response.text
    resultado: dict[str, Any] = response.json()
    return resultado


@pytest.mark.parametrize(("method", "path", "body"), RUTAS)
async def test_rechaza_sin_clave(
    client: httpx.AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = await _call(client, method, path, body)
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_internal_key"


@pytest.mark.parametrize(("method", "path", "body"), RUTAS)
async def test_rechaza_con_clave_incorrecta(
    client: httpx.AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = await _call(client, method, path, body, {"X-Internal-Key": CLAVE_MALA})
    assert response.status_code == 401


async def test_daily_sin_pendientes(db: AsyncSession, client: httpx.AsyncClient) -> None:
    """Con la base limpia `daily` responde 200 y no crea nada."""
    body = await _daily(client)
    assert body == {"alerts": 0, "cleaned": {"tokens": 0, "chat_sessions": 0}}
    assert (await db.execute(select(Notification))).scalars().all() == []


async def test_daily_alerta_sin_actividad_y_deduplica_por_dia(
    db: AsyncSession, client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    """Oportunidad abierta inactiva → aviso al ejecutivo y al administrador, uno por día."""
    company_id = await seed_company(db, "Empresa Inactiva", owner=seed_users["ejecutivo"])
    lead = await seed_lead(db, company_id, executive_id=seed_users["ejecutivo"])
    lead.last_activity_at = datetime.now(UTC) - timedelta(days=30)
    await db.commit()

    first = await _daily(client)
    assert first["alerts"] == 2

    # El mismo día no se repite la alerta (`sin_actividad:{lead}:{fecha}`).
    second = await _daily(client)
    assert second["alerts"] == 0

    rows = (
        (await db.execute(select(Notification).where(Notification.kind == "sin_actividad")))
        .scalars()
        .all()
    )
    assert sorted(row.user_id for row in rows) == sorted(
        [seed_users["admin"], seed_users["ejecutivo"]]
    )
    assert all((row.payload or {})["lead"] == lead.code for row in rows)


async def test_daily_limpia_tokens_vencidos_y_sesiones_antiguas(
    db: AsyncSession, client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    """La limpieza borra tokens vencidos y conversaciones antiguas, sin tocar lo vigente."""
    now = datetime.now(UTC)
    user_id = seed_users["ejecutivo"]
    db.add_all(
        [
            RefreshToken(
                user_id=user_id, token_hash="vencido-refresh", expires_at=now - timedelta(hours=1)
            ),
            RefreshToken(
                user_id=user_id, token_hash="vigente-refresh", expires_at=now + timedelta(days=1)
            ),
            PasswordResetToken(
                user_id=user_id,
                token_hash="vencido-reset",
                expires_at=now - timedelta(hours=1),
                created_at=now - timedelta(hours=2),
            ),
            PasswordResetToken(
                user_id=user_id,
                token_hash="vigente-reset",
                expires_at=now + timedelta(hours=1),
                created_at=now,
            ),
            Conversation(session_id="antigua", updated_at=now - timedelta(days=120)),
            Conversation(session_id="vigente", updated_at=now),
        ]
    )
    await db.commit()

    body = await _daily(client)
    assert body["cleaned"] == {"tokens": 2, "chat_sessions": 1}

    # Segunda ejecución: no queda nada que limpiar.
    again = await _daily(client)
    assert again["cleaned"] == {"tokens": 0, "chat_sessions": 0}

    refreshes = {
        row.token_hash for row in (await db.execute(select(RefreshToken))).scalars()
    }
    resets = {
        row.token_hash for row in (await db.execute(select(PasswordResetToken))).scalars()
    }
    sessions = {
        row.session_id for row in (await db.execute(select(Conversation))).scalars()
    }
    assert refreshes == {"vigente-refresh"}
    assert resets == {"vigente-reset"}
    assert sessions == {"vigente"}

    # Sin alerta de respaldo: la funcionalidad se omitió (`docs/09` §17).
    system_alerts = (
        (await db.execute(select(Notification).where(Notification.kind == "alerta_sistema")))
        .scalars()
        .all()
    )
    assert system_alerts == []
