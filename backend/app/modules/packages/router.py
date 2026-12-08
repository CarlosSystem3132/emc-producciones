"""Rutas HTTP del módulo `packages` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.packages.models import Package
from app.modules.packages.schemas import PackageBase, PackageCreate, PackageReorder, package_out
from app.modules.reservations.models import Reservation
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-paquetes"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/packages")
async def admin_list_packages(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Package), Package, cursor, limit)
    return page_dict([package_out(p) for p in rows], next_cursor)


@admin_router.post("/packages", status_code=201)
async def admin_create_package(
    payload: PackageCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    package = Package(**payload.model_dump())
    db.add(package)
    await db.commit()
    return package_out(package)


@admin_router.post("/packages/reorder")
async def admin_reorder_packages(
    payload: PackageReorder,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    """«Reordenar» (`docs/03` §3.4): aplica el orden indicado por id."""
    packages = {
        package.id: package
        for package in (
            await db.execute(select(Package).where(Package.id.in_(payload.order)))
        ).scalars().all()
    }
    missing = [package_id for package_id in payload.order if package_id not in packages]
    if missing:
        raise ProblemError(404, "not_found", entity="package")
    for position, package_id in enumerate(payload.order):
        packages[package_id].sort_order = position
    await db.commit()
    return {"items": [package_out(packages[package_id]) for package_id in payload.order]}


@admin_router.patch("/packages/{package_id}")
async def admin_patch_package(
    package_id: int, payload: PackageBase, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    package = await db.get(Package, package_id)
    if package is None:
        raise ProblemError(404, "not_found", entity="package")
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(package, field, value)
    await db.commit()
    return package_out(package)


@admin_router.delete("/packages/{package_id}", status_code=204)
async def admin_delete_package(package_id: int, db: DbSession, user: User = AdminUser) -> None:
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


# ------------------------------- público (`docs/04` §6.1) -------------------------------

public_router = APIRouter(prefix="/v1/public", tags=["publico-paquetes"])


@public_router.get("/packages")
async def public_packages(db: DbSession) -> dict[str, Any]:
    """Paquetes activos con precio y beneficios."""
    rows = (
        await db.execute(
            select(Package).where(Package.active.is_(True)).order_by(Package.sort_order)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "price": str(p.price),
                "currency": p.currency,
                "benefits": p.benefits or [],
                "applies_to": p.applies_to,
            }
            for p in rows
        ]
    }
