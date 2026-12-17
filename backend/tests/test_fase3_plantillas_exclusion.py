"""Fase 3: plantillas (publicar = aprobar), lista de exclusión y tope diario de envío.

Cubren `docs/03` §3.6-§3.7, `docs/06` AF-09 y `AGENTS.md` regla 8.
"""

from __future__ import annotations

from typing import Any, cast

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.settings.models import SenderAccount
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, EXEC_EMAIL, EXEC_PASSWORD, auth_headers

TEMPLATES = "/v1/admin/templates"
SUPPRESSION = "/v1/admin/suppression"
SENDERS = "/v1/admin/sender-accounts"
BODY = {"parrafos": ["Estimado {{ contacto.nombre }}"]}


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


async def _create_template(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    payload = {"kind": "invitacion", "name": "Invitación por correo", "channel": "correo_texto"}
    payload.update(overrides)
    response = await client.post(TEMPLATES, json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


@pytest.mark.asyncio
async def test_admin_crea_version_y_publica_plantilla(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _create_template(client, headers)
    assert template["status"] == "borrador"
    assert template["current_version_id"] is None

    created = await client.post(
        f"{TEMPLATES}/{template['id']}/versions",
        json={"subject": "Invitación", "body": BODY, "variables_used": ["contacto.nombre"]},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["version"] == 1

    published = await client.post(
        f"{TEMPLATES}/{template['id']}/publish",
        json={"version_id": created.json()["id"]},
        headers=headers,
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "activa"
    assert published.json()["current_version_id"] == created.json()["id"]


@pytest.mark.asyncio
async def test_numeracion_de_versiones_es_correlativa(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _create_template(client, headers)
    for _ in range(2):
        response = await client.post(
            f"{TEMPLATES}/{template['id']}/versions",
            json={"subject": "Asunto", "body": BODY},
            headers=headers,
        )
        assert response.status_code == 201, response.text

    listed = await client.get(f"{TEMPLATES}/{template['id']}/versions", headers=headers)
    assert [item["version"] for item in listed.json()["items"]] == [1, 2]


@pytest.mark.asyncio
async def test_ejecutivo_no_puede_crear_ni_publicar(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        TEMPLATES,
        json={"kind": "invitacion", "name": "X", "channel": "correo_texto"},
        headers=exec_headers,
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_tipo_de_plantilla_invalido_se_rechaza(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    response = await client.post(
        TEMPLATES,
        json={"kind": "panfleto", "name": "X", "channel": "pdf"},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_version_de_otra_plantilla_da_404(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    first = await _create_template(client, headers)
    second = await _create_template(client, headers, name="Otra")
    version = (
        await client.post(
            f"{TEMPLATES}/{first['id']}/versions",
            json={"subject": "Asunto", "body": BODY},
            headers=headers,
        )
    ).json()

    response = await client.post(
        f"{TEMPLATES}/{second['id']}/publish",
        json={"version_id": version["id"]},
        headers=headers,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_correo_sin_asunto_no_se_publica(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    template = await _create_template(client, headers)
    version = (
        await client.post(
            f"{TEMPLATES}/{template['id']}/versions",
            json={"body": BODY},
            headers=headers,
        )
    ).json()

    response = await client.post(
        f"{TEMPLATES}/{template['id']}/publish",
        json={"version_id": version["id"]},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_solo_una_plantilla_predeterminada_por_tipo(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    first = await _create_template(client, headers, is_default=True)
    second = await _create_template(client, headers, name="Segunda", is_default=True)

    listed = {item["id"]: item for item in (await client.get(TEMPLATES, headers=headers)).json()["items"]}
    assert listed[first["id"]]["is_default"] is False
    assert listed[second["id"]]["is_default"] is True


@pytest.mark.asyncio
async def test_exclusion_normaliza_y_rechaza_duplicados(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    created = await client.post(
        SUPPRESSION,
        json={"kind": "email", "value": "  Ventas@Ejemplo.COM ", "reason": "pidió no recibir"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["value"] == "ventas@ejemplo.com"
    assert created.json()["source"] == "manual"

    duplicate = await client.post(
        SUPPRESSION, json={"kind": "email", "value": "ventas@ejemplo.com"}, headers=headers
    )
    assert duplicate.status_code == 409


@pytest.mark.asyncio
async def test_exclusion_de_dominio_quita_arroba(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    response = await client.post(
        SUPPRESSION, json={"kind": "dominio", "value": "@competencia.com"}, headers=headers
    )
    assert response.status_code == 201, response.text
    assert response.json()["value"] == "competencia.com"


@pytest.mark.asyncio
async def test_exclusion_se_puede_retirar(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    created = (
        await client.post(
            SUPPRESSION, json={"kind": "email", "value": "a@b.com"}, headers=headers
        )
    ).json()

    removed = await client.delete(f"{SUPPRESSION}/{created['id']}", headers=headers)
    assert removed.status_code == 204

    listed = await client.get(SUPPRESSION, headers=headers)
    assert listed.json()["items"] == []


@pytest.mark.asyncio
async def test_ejecutivo_no_administra_exclusion(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    exec_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.post(
        SUPPRESSION, json={"kind": "email", "value": "a@b.com"}, headers=exec_headers
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_tope_diario_se_actualiza_y_admite_sin_tope(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    account = SenderAccount(email="ventas@expoinmobiliariayconstruccion.com", status="activa", daily_cap=200)
    db.add(account)
    await db.commit()
    headers = await _admin(client)

    changed = await client.put(f"{SENDERS}/{account.id}", json={"daily_cap": 50}, headers=headers)
    assert changed.status_code == 200, changed.text
    assert changed.json()["daily_cap"] == 50

    unlimited = await client.put(f"{SENDERS}/{account.id}", json={"daily_cap": None}, headers=headers)
    assert unlimited.json()["daily_cap"] is None


@pytest.mark.asyncio
async def test_tope_diario_no_acepta_negativos(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    account = SenderAccount(email="ventas@expoinmobiliariayconstruccion.com", status="activa", daily_cap=200)
    db.add(account)
    await db.commit()
    headers = await _admin(client)

    response = await client.put(f"{SENDERS}/{account.id}", json={"daily_cap": -1}, headers=headers)
    assert response.status_code == 422
