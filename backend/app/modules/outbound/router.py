"""Rutas HTTP de exclusión y cuentas de envío para el administrador (`docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.modules.audit import service as audit_service
from app.modules.outbound import suppression as suppression_service
from app.modules.outbound.schemas import SenderAccountPut, SuppressionCreate
from app.modules.settings.models import SenderAccount
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-envios"])

AdminUser = Depends(require_roles("admin"))


@admin_router.get("/suppression")
async def list_suppression(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    rows = await suppression_service.list_all(db)
    return {"items": [suppression_service.suppression_out(row) for row in rows]}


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
