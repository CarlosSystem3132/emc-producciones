"""Administración de inventario: zonas, stands y paquetes (`docs/04` §6.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api import serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import Package, Reservation, Stand, StandEvent, User, Zone
from app.pagination import page_dict, paginate
from app.schemas.inventory import (
    BulkPrice,
    PackageBase,
    PackageCreate,
    StandCreate,
    StandPatch,
    StandTransition,
    ZoneCreate,
)
from app.services import stands as stands_service

router = APIRouter(prefix="/v1/admin", tags=["admin-inventario"])

AdminUser = Depends(require_roles("admin"))


@router.get("/zones")
async def list_zones(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    rows = (await db.execute(select(Zone).order_by(Zone.id))).scalars()
    return {"items": [serializers.zone_out(z) for z in rows], "next_cursor": None}


@router.post("/zones", status_code=201)
async def create_zone(
    payload: ZoneCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    data = payload
    existing = await db.execute(select(Zone).where(Zone.name == data.name))
    if existing.scalar_one_or_none() is not None:
        raise ProblemError(409, "conflict", reason="zone_exists")
    zone = Zone(name=data.name)
    db.add(zone)
    await db.commit()
    return serializers.zone_out(zone)


@router.patch("/zones/{zone_id}")
async def patch_zone(
    zone_id: int, payload: ZoneCreate, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    zone = await db.get(Zone, zone_id)
    if zone is None:
        raise ProblemError(404, "not_found", entity="zone")
    zone.name = payload.name
    await db.commit()
    return serializers.zone_out(zone)


@router.get("/stands")
async def list_stands(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Stand), Stand, cursor, limit)
    return page_dict([serializers.stand_out(s) for s in rows], next_cursor)


@router.post("/stands", status_code=201)
async def create_stand(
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
        notes=payload.notes,
        enabled=payload.enabled if payload.enabled is not None else True,
        updated_at=datetime.now(UTC),
    )
    db.add(stand)
    await db.commit()
    return serializers.stand_out(stand)


@router.get("/stands/{stand_id}")
async def get_stand(
    stand_id: int,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    stand = await _get_stand(db, stand_id)
    return serializers.stand_out(stand)


@router.patch("/stands/{stand_id}")
async def patch_stand(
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
    return serializers.stand_out(stand)


@router.post("/stands/{stand_id}/transition")
async def transition_stand(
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
    return serializers.stand_out(stand)


@router.get("/stands/{stand_id}/events")
async def stand_events(
    stand_id: int,
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    await _get_stand(db, stand_id)
    stmt = select(StandEvent).where(StandEvent.stand_id == stand_id)
    rows, next_cursor = await paginate(db, stmt, StandEvent, cursor, limit)
    return page_dict([serializers.stand_event_out(e) for e in rows], next_cursor)


@router.post("/stands/bulk-price")
async def bulk_price(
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


@router.get("/packages")
async def list_packages(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Package), Package, cursor, limit)
    return page_dict([serializers.package_out(p) for p in rows], next_cursor)


@router.post("/packages", status_code=201)
async def create_package(
    payload: PackageCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    package = Package(**payload.model_dump())
    db.add(package)
    await db.commit()
    return serializers.package_out(package)


@router.patch("/packages/{package_id}")
async def patch_package(
    package_id: int, payload: PackageBase, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    package = await db.get(Package, package_id)
    if package is None:
        raise ProblemError(404, "not_found", entity="package")
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(package, field, value)
    await db.commit()
    return serializers.package_out(package)


@router.delete("/packages/{package_id}", status_code=204)
async def delete_package(package_id: int, db: DbSession, user: User = AdminUser) -> None:
    """Un paquete con ventas se desactiva, no se elimina (`docs/03` §3)."""
    package = await db.get(Package, package_id)
    if package is None:
        raise ProblemError(404, "not_found", entity="package")
    sold = await db.execute(
        select(Reservation).where(Reservation.package_id == package_id).limit(1)
    )
    if sold.scalars().first() is not None:
        raise ProblemError(409, "company_has_sales")
    await db.delete(package)
    await db.commit()


async def _get_stand(db: DbSession, stand_id: int) -> Stand:
    stand = await db.get(Stand, stand_id)
    if stand is None:
        raise ProblemError(404, "not_found", entity="stand")
    return stand
