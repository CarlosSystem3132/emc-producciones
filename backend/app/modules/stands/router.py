"""Rutas HTTP del módulo `stands` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.stands import service as stands_service
from app.modules.stands.models import Stand, StandEvent, Zone
from app.modules.stands.schemas import (
    BulkPrice,
    StandCreate,
    StandPatch,
    StandTransition,
    ZoneCreate,
    stand_event_out,
    stand_out,
    zone_out,
)
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-inventario"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-inventario"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/zones")
async def admin_list_zones(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    rows = (await db.execute(select(Zone).order_by(Zone.id))).scalars()
    return {"items": [zone_out(z) for z in rows], "next_cursor": None}


@admin_router.post("/zones", status_code=201)
async def admin_create_zone(
    payload: ZoneCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    data = payload
    existing = await db.execute(select(Zone).where(Zone.name == data.name))
    if existing.scalar_one_or_none() is not None:
        raise ProblemError(409, "conflict", reason="zone_exists")
    zone = Zone(name=data.name)
    db.add(zone)
    await db.commit()
    return zone_out(zone)


@admin_router.patch("/zones/{zone_id}")
async def admin_patch_zone(
    zone_id: int, payload: ZoneCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    zone = await db.get(Zone, zone_id)
    if zone is None:
        raise ProblemError(404, "not_found", entity="zone")
    zone.name = payload.name
    await db.commit()
    return zone_out(zone)


@admin_router.get("/stands")
async def admin_list_stands(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Stand), Stand, cursor, limit)
    return page_dict([stand_out(s) for s in rows], next_cursor)


@admin_router.post("/stands", status_code=201)
async def admin_create_stand(
    payload: StandCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    if (await db.execute(select(Stand).where(Stand.code == payload.code))).scalar_one_or_none():
        raise ProblemError(409, "conflict", reason="stand_code_exists")
    stand = Stand(
        code=payload.code,
        zone_id=payload.zone_id,
        type=payload.type,
        area_m2=payload.area_m2 or 9,
        price_per_m2=payload.price_per_m2,
        currency=payload.currency or "$us",
        map_ref=payload.map_ref,
        location_label=payload.location_label,
        notes=payload.notes,
        enabled=payload.enabled if payload.enabled is not None else True,
        updated_at=datetime.now(UTC),
    )
    db.add(stand)
    await db.commit()
    return stand_out(stand)


@admin_router.get("/stands/{stand_id}")
async def admin_get_stand(
    stand_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    stand = await _get_stand(db, stand_id)
    return stand_out(stand)


@admin_router.patch("/stands/{stand_id}")
async def admin_patch_stand(
    stand_id: int, payload: StandPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    stand = await _get_stand(db, stand_id)
    data = payload.model_dump(exclude_none=True)
    if data.get("enabled") is False:
        await stands_service.disable_stand(db, stand, actor_id=user.id)
        data.pop("enabled")
    for field, value in data.items():
        setattr(stand, field, value)
    if data:
        stand.updated_at = datetime.now(UTC)
        await db.commit()
    return stand_out(stand)


@admin_router.post("/stands/{stand_id}/transition")
async def admin_transition_stand(
    stand_id: int, payload: StandTransition, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    stand = await _get_stand(db, stand_id)
    await stands_service.manual_transition(
        db, stand,
        to_status=payload.to_status,
        actor_id=user.id,
        is_admin=True,
        reason=payload.reason,
        lead_stage=payload.lead_stage,
    )
    return stand_out(stand)


@admin_router.get("/stands/{stand_id}/events")
async def admin_stand_events(
    stand_id: int,
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    await _get_stand(db, stand_id)
    stmt = select(StandEvent).where(StandEvent.stand_id == stand_id)
    rows, next_cursor = await paginate(db, stmt, StandEvent, cursor, limit)
    return page_dict([stand_event_out(e) for e in rows], next_cursor)


@admin_router.post("/stands/bulk-price")
async def admin_bulk_price(
    payload: BulkPrice,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    stmt = select(Stand)
    if payload.zone_id is not None:
        stmt = stmt.where(Stand.zone_id == payload.zone_id)
    if payload.type is not None:
        stmt = stmt.where(Stand.type == payload.type)
    stands = list((await db.execute(stmt)).scalars())
    for stand in stands:
        stand.price_per_m2 = payload.price_per_m2
        stand.updated_at = datetime.now(UTC)
    await db.commit()
    return {"updated": len(stands)}

async def _get_stand(db: DbSession, stand_id: int) -> Stand:
    stand = await db.get(Stand, stand_id)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    return stand

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.get("/stands")
async def exec_list_stands(
    db: DbSession,
    user: User = ExecUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    """El ejecutivo lee el plano completo pero sin clientes ajenos (`docs/04` §5):
    los datos del titular solo aparecen si el lead es suyo."""
    rows, next_cursor = await paginate(db, select(Stand), Stand, cursor, limit)
    items = [stand_out(stand) for stand in rows]
    for item, stand in zip(items, rows, strict=True):
        if stand.held_by_lead_id is None:
            continue
        from app.modules.leads.models import Lead

        lead = await db.get(Lead, stand.held_by_lead_id)
        if lead is not None and lead.executive_id != user.id and user.role != "admin":
            item["held_by_lead_id"] = None
    return page_dict(items, next_cursor)


# ------------------------------- público (`docs/04` §6.1) -------------------------------

public_router = APIRouter(prefix="/v1/public", tags=["publico-inventario"])

# `GET /v1/public/stands` se cachea 5 s en memoria (`docs/02` §1.3).
_CACHE_TTL_SECONDS = 5
_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


@public_router.get("/stands")
async def public_stands(db: DbSession, response: Response) -> dict[str, Any]:
    """Plano público: 3 estados y datos de venta, sin temporizadores ni clientes.

    `bloqueado_temporal` se publica como `reservado` (`docs/02` §3): el plano nunca
    expone que un stand está bloqueado transitoriamente.
    """
    import time

    cached = _cache.get("stands")
    if cached is not None and time.monotonic() - cached[0] < _CACHE_TTL_SECONDS:
        rows = cached[1]
    else:
        rows = await stands_service.public_stands_data(db)
        _cache["stands"] = (time.monotonic(), rows)

    payload = {"items": rows}
    digest = hashlib.sha256(repr(rows).encode()).hexdigest()[:32]
    etag = f'"{digest}"' 
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=5"
    return payload
