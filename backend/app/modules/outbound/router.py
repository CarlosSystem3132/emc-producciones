"""Rutas HTTP de exclusión y cuentas de envío para el administrador (`docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select

from app.core import scope
from app.core.clock import utc_now
from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.audit import service as audit_service
from app.modules.outbound import suppression as suppression_service
from app.modules.outbound.models import OutboundMessage
from app.modules.outbound.schemas import SenderAccountPut, SuppressionCreate
from app.modules.outbound.service import outbound_out
from app.modules.settings.models import SenderAccount
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-envios"])
exec_router = APIRouter(prefix="/v1/exec", tags=["exec-envios"])

AdminUser = Depends(require_roles("admin"))
ExecUser = Depends(require_roles("ejecutivo", "admin"))


@admin_router.get("/suppression")
async def list_suppression(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    rows = await suppression_service.list_all(db)
    return {"items": [suppression_service.suppression_out(row) for row in rows]}


@admin_router.get("/outbound")
async def list_outbound(
    db: DbSession,
    user: User = AdminUser,
    status: str | None = Query(None),
    kind: str | None = Query(None),
    company_id: int | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    """Cola de envíos (`docs/03` §3.8): estado, destinatario y fecha."""
    stmt = select(OutboundMessage)
    if status is not None:
        stmt = stmt.where(OutboundMessage.status == status)
    if kind is not None:
        stmt = stmt.where(OutboundMessage.kind == kind)
    if company_id is not None:
        stmt = stmt.where(OutboundMessage.company_id == company_id)
    rows, next_cursor = await paginate(db, stmt, OutboundMessage, cursor, limit)
    return page_dict([outbound_out(row) for row in rows], next_cursor)


@exec_router.get("/companies/{company_id}/outbound")
async def exec_company_outbound(
    company_id: int,
    db: DbSession,
    user: User = ExecUser,
) -> dict[str, Any]:
    """Pestaña «Envíos» de la ventana de la empresa (`docs/03` §4.2): su cartera."""
    company = await scope.get_company(db, user, company_id)
    if company is None:
        raise ProblemError(404, "not_found", entity="company")
    rows = (
        await db.execute(
            select(OutboundMessage)
            .where(OutboundMessage.company_id == company_id)
            .order_by(OutboundMessage.id.desc())
            .limit(50)
        )
    ).scalars().all()
    return {"items": [outbound_out(row) for row in rows]}


@admin_router.post("/outbound/{outbound_id}/cancel")
async def cancel_outbound(
    outbound_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Cancelar envío» de un mensaje aún en cola (`docs/03` §3.8)."""
    from app.modules.outbound import service as outbound_service

    message = await db.get(OutboundMessage, outbound_id)
    if message is None:
        raise ProblemError(404, "not_found", entity="outbound_message")
    await outbound_service.cancel(db, message)
    audit_service.record(
        db, action="envio_cancelado", entity="outbound_message", entity_id=str(outbound_id),
        actor_user_id=user.id, diff={"to": message.to_address},
    )
    await db.commit()
    return outbound_out(message)


@admin_router.post("/suppression", status_code=status.HTTP_201_CREATED)
async def add_suppression(
    payload: SuppressionCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    row = await suppression_service.add(
        db, kind=payload.kind, value=payload.value, reason=payload.reason, user_id=user.id
    )
    audit_service.record(
        db, action="exclusion_agregada", entity="suppression", entity_id=str(row.id),
        actor_user_id=user.id, diff={"kind": row.kind, "value": row.value},
    )
    await db.commit()
    return suppression_service.suppression_out(row)


@admin_router.delete("/suppression/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_suppression(item_id: int, db: DbSession, user: User = AdminUser) -> Response:
    row = await suppression_service.remove(db, item_id)
    audit_service.record(
        db, action="exclusion_retirada", entity="suppression", entity_id=str(item_id),
        actor_user_id=user.id, diff={"kind": row.kind, "value": row.value},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _sender_out(account: SenderAccount) -> dict[str, Any]:
    return {
        "id": account.id,
        "email": account.email,
        "status": account.status,
        "daily_cap": account.daily_cap,
    }


@admin_router.get("/sender-accounts")
async def list_sender_accounts(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    rows = (await db.execute(select(SenderAccount).order_by(SenderAccount.id))).scalars().all()
    return {"items": [_sender_out(account) for account in rows]}


@admin_router.put("/sender-accounts/{account_id}")
async def put_sender_cap(
    account_id: int, payload: SenderAccountPut, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    account = await db.get(SenderAccount, account_id)
    if account is None:
        raise ProblemError(404, "not_found", entity="sender_account")
    previous = account.daily_cap
    account.daily_cap = payload.daily_cap
    audit_service.record(
        db, action="tope_envio_actualizado", entity="sender_account", entity_id=str(account_id),
        actor_user_id=user.id, diff={"daily_cap": {"antes": previous, "despues": payload.daily_cap}},
    )
    await db.commit()
    return _sender_out(account)


@admin_router.post("/sender-accounts/{account_id}/test")
async def test_sender_account(
    account_id: int, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    """«Enviar correo de prueba» (`docs/03` §3.8): sale por la cola, como todo envío."""
    from app.modules.outbound import service as outbound_service

    account = await db.get(SenderAccount, account_id)
    if account is None:
        raise ProblemError(404, "not_found", entity="sender_account")
    message = await outbound_service.enqueue(
        db,
        kind=outbound_service.KIND_INTERNO,
        to_address=account.email,
        subject="Correo de prueba — EMC Producciones",
        body=(
            "Este es un correo de prueba de la cuenta de envío de EMC Producciones. "
            "Si lo recibió, la cuenta envía correctamente."
        ),
        idempotency_key=f"prueba-cuenta:{account.id}:{int(utc_now().timestamp())}",
    )
    await db.commit()
    await outbound_service.notify_outbound_ready(db)
    return {"queued": message is not None, "outbound_id": message.id if message else None}
