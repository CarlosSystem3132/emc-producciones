"""API interna para n8n y Northflank Cron `/v1/internal/*` (`docs/04` §6.5).

Todas las rutas exigen `X-Internal-Key` (401 sin ella o con clave incorrecta).
Son idempotentes y **registran una fila en `automation_runs`** en cada llamada:
con ese latido `/health/automation` detecta que Northflank Cron o n8n se detuvo
(`docs/06` §3.1).

Reglas (`AGENTS.md` regla 4): n8n solo transporta el correo y Northflank Cron solo
dispara `tick`/`daily`; la API decide. Estos routers son delgados: no hay reglas de
negocio aquí, solo delegar y registrar. Las rutinas viven en `internal.tasks` y se
ejecutan **únicamente** cuando Northflank Cron llama a estas rutas (`docs/12`
DEC-12): no hay scheduler dentro del proceso web de Render.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.deps import DbSession, require_internal_key
from app.modules.documents import service as documents_service
from app.modules.inbound import service as inbound_service
from app.modules.internal import service as internal_service
from app.modules.internal import tasks
from app.modules.notifications.service import notify_admins
from app.modules.outbound import service as outbound_service
from app.modules.outbound.models import OutboundMessage

router = APIRouter(
    prefix="/v1/internal",
    tags=["interna"],
    dependencies=[Depends(require_internal_key)],
)


class OutboundClaimRequest(BaseModel):
    limit: int = 10


class OutboundResultRequest(BaseModel):
    claim_token: str
    status: str
    error: str | None = None


class SystemAlertRequest(BaseModel):
    workflow: str
    message: str


class InboundIngestRequest(BaseModel):
    """Correo entregado por n8n (`docs/04` §6.5, AF-03B). Cuerpo no confiable."""

    model_config = ConfigDict(populate_by_name=True)

    message_id: str
    in_reply_to: str | None = None
    references: str | None = None
    sender: str = Field(alias="from")
    recipient: str = Field(alias="to")
    subject: str = ""
    body_text: str = ""


async def _record(db: DbSession, workflow: str, processed: int, detail: Any = None) -> None:
    await internal_service.record_automation_run(
        db, workflow=workflow, processed=processed, detail=detail
    )


@router.post("/outbound/claim")
async def outbound_claim(body: OutboundClaimRequest, db: DbSession) -> list[dict[str, Any]]:
    """Entrega mensajes en cola (`docs/06` AF-03)."""
    delivered = await outbound_service.claim(db, limit=body.limit)
    await _record(db, "dispatch_outbound", len(delivered))
    return delivered


@router.post("/outbound/{outbound_id}/result")
async def outbound_result(
    outbound_id: int, body: OutboundResultRequest, db: DbSession
) -> dict[str, Any]:
    """Resultado del envío (`docs/06` AF-03 paso 4)."""
    result = await outbound_service.report_result(
        db,
        message_id=outbound_id,
        claim_token=body.claim_token,
        status=body.status,
        error=body.error,
    )
    await _record(db, "dispatch_outbound", 1, detail={"message": outbound_id, "status": body.status})
    return result


@router.get("/documents/{document_id}/pdf", response_class=Response)
async def document_pdf(document_id: int, claim_token: str, db: DbSession) -> Response:
    """PDF del documento asociado a un reclamo (`docs/06` AF-03 paso 3).

    El `claim_token` limita la descarga al envío que se está entregando: sin un
    reclamo vigente que referencie el documento no se entrega nada.
    """
    linked = (
        await db.execute(
            select(OutboundMessage.id).where(
                OutboundMessage.document_id == document_id,
                OutboundMessage.claim_token == claim_token,
                OutboundMessage.status == outbound_service.STATUS_ENVIANDO,
            )
        )
    ).scalar_one_or_none()
    if linked is None:
        return Response(status_code=status.HTTP_404_NOT_FOUND)

    payload = await documents_service.render_pdf(db, document_id)
    await _record(db, "dispatch_outbound", 1, detail={"document": document_id})
    return Response(content=payload, media_type="application/pdf")


@router.post("/inbound/ingest")
async def inbound_ingest(body: InboundIngestRequest, db: DbSession) -> dict[str, Any]:
    """Ingreso de correo entrante (`docs/06` AF-03B). Idempotente por `message_id`."""
    result = await inbound_service.ingest_message(
        db,
        message_id=body.message_id,
        in_reply_to=body.in_reply_to,
        references=body.references,
        from_address=body.sender,
        to_address=body.recipient,
        subject=body.subject,
        body_text=body.body_text,
    )
    await _record(db, "ingest_inbound", 1, detail={"status": result["status"]})
    return result


@router.post("/automation/tick")
async def tick(db: DbSession) -> dict[str, Any]:
    """Tareas programadas cada minuto (`docs/06` AF-02, `docs/08` §11.1).

    Ruta delgada sobre `internal.tasks`: Northflank Cron la llama cada minuto y la
    API ejecuta las transiciones pendientes de forma idempotente.

    **La corrección no depende de n8n:** los bloqueos vencidos se exponen como
    Disponibles en toda lectura (`docs/02` §3); estas tareas solo persisten el
    efecto (evento, alerta y correo N1).
    """
    return await tasks.run_tick(db)


@router.post("/automation/daily")
async def daily(db: DbSession) -> dict[str, Any]:
    """Alertas de inactividad y limpieza diaria (`docs/06` AF-02, `docs/08` §11.1).

    Northflank Cron la llama a las 08:00, de lunes a sábado, en `America/La_Paz`.
    """
    return await tasks.run_daily(db)


@router.post("/alerts/system")
async def system_alert(body: SystemAlertRequest, db: DbSession) -> dict[str, int]:
    """Alerta de sistema desde el Error Trigger de n8n (`docs/06` §3)."""
    created = await notify_admins(
        db,
        kind="alerta_sistema",
        payload={"workflow": body.workflow, "message": body.message},
        dedup_key=f"alerta_sistema:{body.workflow}:{body.message}",
    )
    await _record(db, "error_notify", created, detail={"workflow": body.workflow})
    return {"created": created}
