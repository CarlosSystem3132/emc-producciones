"""API interna para n8n `/v1/internal/*` (`docs/04` §6.5).

Todas las rutas exigen `X-Internal-Key` (401 sin ella o con clave incorrecta).
En la Fase 0 solo se implementa la autenticación: la lógica de cada endpoint
llega en su fase (Fase 2: `tick`, `outbound/*`; Fase 3: `documents/*`, `daily`;
Fase 5: `alerts/system`) y hasta entonces responde 501 `not_implemented`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from app.api.deps import require_internal_key

router = APIRouter(
    prefix="/v1/internal",
    tags=["interna"],
    dependencies=[Depends(require_internal_key)],
)

_NOT_IMPLEMENTED = status.HTTP_501_NOT_IMPLEMENTED


class OutboundClaimRequest(BaseModel):
    limit: int = 10


class OutboundResultRequest(BaseModel):
    claim_token: str
    status: str
    error: str | None = None


class SystemAlertRequest(BaseModel):
    workflow: str
    message: str


def _pending() -> dict[str, str]:
    return {"detail": "not_implemented"}


@router.post("/outbound/claim", status_code=_NOT_IMPLEMENTED)
async def outbound_claim(_body: OutboundClaimRequest) -> dict[str, Any]:
    return _pending()


@router.get("/documents/{document_id}/pdf", status_code=_NOT_IMPLEMENTED)
async def document_pdf(document_id: int, claim_token: str) -> dict[str, Any]:
    return _pending()


@router.post("/outbound/{outbound_id}/result", status_code=_NOT_IMPLEMENTED)
async def outbound_result(outbound_id: int, _body: OutboundResultRequest) -> dict[str, Any]:
    return _pending()


@router.post("/tick", status_code=_NOT_IMPLEMENTED)
async def tick() -> dict[str, Any]:
    return _pending()


@router.post("/daily", status_code=_NOT_IMPLEMENTED)
async def daily() -> dict[str, Any]:
    return _pending()


@router.post("/alerts/system", status_code=_NOT_IMPLEMENTED)
async def system_alert(_body: SystemAlertRequest) -> dict[str, Any]:
    return _pending()
