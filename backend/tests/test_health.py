"""Salud: `/health` sin base y `/ready` con base (`docs/04` §6.5)."""

from __future__ import annotations

import httpx


async def test_health_sin_base(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_con_base(client: httpx.AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
