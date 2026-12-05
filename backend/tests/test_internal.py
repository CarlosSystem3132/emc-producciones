"""API interna de n8n (`docs/04` §6.5 y §8).

Criterio de salida de Fase 0: `/v1/internal/*` rechaza sin `X-Internal-Key`.
Los endpoints llegan con su fase (`docs/09` §1): hoy solo `daily` sigue pendiente.
"""

from __future__ import annotations

import httpx
import pytest

CLAVE_OK = "clave-interna-de-pruebas"
CLAVE_MALA = "clave-incorrecta"

RUTAS: list[tuple[str, str, dict[str, object] | None]] = [
    ("POST", "/v1/internal/outbound/claim", {"limit": 5}),
    ("GET", "/v1/internal/documents/1/pdf?claim_token=abc", None),
    ("POST", "/v1/internal/outbound/7/result", {"claim_token": "abc", "status": "enviado"}),
    ("POST", "/v1/internal/tick", None),
    ("POST", "/v1/internal/daily", None),
    ("POST", "/v1/internal/alerts/system", {"workflow": "tick", "message": "aviso"}),
]


async def _call(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    body: dict | None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return await client.request(
        method, path, json=None if method == "GET" else (body or {}), headers=headers
    )


@pytest.mark.parametrize(("method", "path", "body"), RUTAS)
async def test_rechaza_sin_clave(
    client: httpx.AsyncClient, method: str, path: str, body: dict | None
) -> None:
    response = await _call(client, method, path, body)
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_internal_key"


@pytest.mark.parametrize(("method", "path", "body"), RUTAS)
async def test_rechaza_con_clave_incorrecta(
    client: httpx.AsyncClient, method: str, path: str, body: dict | None
) -> None:
    response = await _call(client, method, path, body, {"X-Internal-Key": CLAVE_MALA})
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"), [("POST", "/v1/internal/daily", None)]
)
async def test_autenticada_pero_pendiente_de_su_fase(
    client: httpx.AsyncClient, method: str, path: str, body: dict | None
) -> None:
    """`daily` es de Fase 3: hasta entonces responde 501 con la clave válida."""
    response = await _call(client, method, path, body, {"X-Internal-Key": CLAVE_OK})
    assert response.status_code == 501
    assert response.json()["detail"] == "not_implemented"
