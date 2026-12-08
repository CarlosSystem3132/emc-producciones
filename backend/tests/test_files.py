"""Permisos de acceso a adjuntos (`docs/04` §5, §6.3 y §6.4)."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import ExecutiveProfile
from tests.conftest import EXEC_EMAIL, EXEC_PASSWORD, auth_headers


@pytest.mark.asyncio
async def test_ejecutivo_no_puede_firmar_archivo_ajeno(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Una llave válida conocida no debe permitir leer archivos de otra cartera."""
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.get(
        "/v1/exec/files/url",
        params={"key": "comprobante/archivo-de-otra-cartera.pdf"},
        headers=headers,
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "not_found"


@pytest.mark.asyncio
async def test_ejecutivo_solo_puede_firmar_su_avatar(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    await db.execute(
        update(ExecutiveProfile)
        .where(ExecutiveProfile.user_id == seed_users["ejecutivo"])
        .values(avatar_key="avatar/propio.png")
    )
    await db.commit()
    headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    response = await client.get(
        "/v1/exec/files/url", params={"key": "avatar/propio.png"}, headers=headers
    )
    # El permiso se concede; en pruebas locales sin R2 la firma responde 503.
    assert response.status_code == 503
    assert response.json()["detail"] == "storage_not_configured"
