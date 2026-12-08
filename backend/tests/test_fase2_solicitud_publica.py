"""Flujo público de solicitud y bloqueo (docs/02 §2 y docs/06 AF-01)."""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Rubro
from app.modules.leads.models import Lead
from app.modules.stands.models import STAND_BLOQUEADO_TEMPORAL, Stand


async def test_solicitud_publica_bloquea_stand_y_es_idempotente(
    client: httpx.AsyncClient,
    db: AsyncSession,
    seed_users: dict[str, int],
    seed_catalog: dict[str, int],
) -> None:
    db.add(Rubro(name="Construcción", priority=1, active=True))
    await db.commit()
    payload = {
        "empresa": "Constructora de Prueba",
        "correo": "contacto@example.com",
        "rubro": "Construcción",
        "pais": "Bolivia",
        "whatsapp": "+59170000002",
        "stands": [{"stand_id": seed_catalog["stand_a"], "package_id": None}],
    }
    headers = {
        "Idempotency-Key": "solicitud-web-fase2-001",
        "X-Forwarded-For": "198.51.100.41",
    }

    first = await client.post("/v1/public/requests", json=payload, headers=headers)
    assert first.status_code == 201, first.text
    assert first.json()["code"].startswith("EMC-")
    assert first.json()["expires_at"]
    assert first.json()["constancia_url"]

    repeated = await client.post("/v1/public/requests", json=payload, headers=headers)
    assert repeated.status_code == 201
    assert repeated.json() == first.json()
    assert len((await db.execute(select(Lead))).scalars().all()) == 1

    stand = await db.get(Stand, seed_catalog["stand_a"])
    assert stand is not None
    assert stand.status == STAND_BLOQUEADO_TEMPORAL


async def test_solicitud_publica_rechaza_honeypot(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/v1/public/requests",
        json={
            "empresa": "Constructora de Prueba",
            "correo": "contacto@constructora.test",
            "rubro": "Construcción",
            "pais": "Bolivia",
            "whatsapp": "+59170000002",
            "web": "bot",
        },
    )
    assert response.status_code == 422
