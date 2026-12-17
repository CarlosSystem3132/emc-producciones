"""Rutas de salud y disponibilidad (`docs/02` §1.3).

`/health` no toca la base; `/ready` sí; `/health/automation` resume el estado de
la automatización (latido de Northflank Cron y de n8n en `automation_runs`) para
la vigilancia externa de `docs/06` AF-11.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import text

from app.core.deps import DbSession

router = APIRouter(tags=["salud"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: DbSession) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="database_unavailable"
        ) from exc
    return {"status": "ok"}


@router.get("/health/automation")
async def health_automation(db: DbSession, response: Response) -> dict[str, str]:
    """Estado de la automatización (`docs/02` §1.3, `docs/06` AF-11).

    Devuelve solo `ok` o `error`; `error` responde 503 para que cron-job.org avise
    al administrador. La comprobación es la del último latido registrado en
    `automation_runs` (`docs/04` §6.5).
    """
    from app.modules.internal import service as internal_service

    report = await internal_service.automation_health(db)
    if report["status"] != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": report["status"]}
