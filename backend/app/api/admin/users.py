"""Administración de usuarios, ejecutivos y reparto (`docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api import serializers
from app.api.deps import DbSession, require_roles
from app.errors import ProblemError
from app.models import ExecutiveProfile, Lead, User
from app.pagination import page_dict, paginate
from app.schemas.users import ExecutiveProfilePatch, UserCreate, UserPatch
from app.services import users_admin

router = APIRouter(prefix="/v1/admin", tags=["admin-usuarios"])

AdminUser = Depends(require_roles("admin"))


@router.get("/users")
async def list_users(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(User), User, cursor, limit)
    return page_dict([serializers.user_out(u) for u in rows], next_cursor)


@router.post("/users", status_code=201)
async def create_user(payload: UserCreate, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    created, temp_password = await users_admin.create_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        actor_user_id=user.id,
        password=payload.password,
        display_name=payload.display_name,
        job_title=payload.job_title,
        whatsapp_e164=payload.whatsapp_e164,
        public_email=str(payload.public_email) if payload.public_email else None,
        accepts_assignments=payload.accepts_assignments,
    )
    return {**serializers.user_out(created), "temp_password": temp_password}


@router.patch("/users/{user_id}")
async def patch_user(
    user_id: int, payload: UserPatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    target = await db.get(User, user_id)
    if target is None:
        raise ProblemError(404, "not_found", entity="user")
    if payload.full_name is not None:
        target.full_name = payload.full_name
    if payload.email is not None:
        target.email = payload.email
    await db.commit()
    return serializers.user_out(target)


@router.post("/users/{user_id}/block")
async def block_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="bloqueado", actor_user_id=user.id)
    return serializers.user_out(target)


@router.post("/users/{user_id}/unblock")
async def unblock_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="activo", actor_user_id=user.id)
    return serializers.user_out(target)


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="inactivo", actor_user_id=user.id)
    return serializers.user_out(target)


@router.post("/users/{user_id}/reset-password")
async def reset_password(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    temp_password = await users_admin.reset_password(db, target, actor_user_id=user.id)
    return {**serializers.user_out(target), "temp_password": temp_password}


@router.get("/executives")
async def list_executives(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    """Ejecutivos con perfil, carga y métricas (`docs/04` §6.3)."""
    stmt = select(User).where(User.role == "ejecutivo")
    rows, next_cursor = await paginate(db, stmt, User, cursor, limit)
    items = []
    for executive in rows:
        profile = await db.get(ExecutiveProfile, executive.id)
        load_row = await db.execute(
            select(func.count(Lead.id)).where(
                Lead.executive_id == executive.id,
                Lead.stage.not_in(("vendido", "descartado")),
            )
        )
        items.append(serializers.executive_out(executive, profile, int(load_row.scalar_one())))
    return page_dict(items, next_cursor)


@router.patch("/executives/{user_id}/profile")
async def patch_executive_profile(
    user_id: int, payload: ExecutiveProfilePatch, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    if target.role != "ejecutivo":
        raise ProblemError(422, "validation_error", reason="not_an_executive")
    profile = await db.get(ExecutiveProfile, user_id)
    if profile is None:
        profile = ExecutiveProfile(user_id=user_id, display_name=target.full_name)
        db.add(profile)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(profile, field, value)
    await db.commit()
    return serializers.executive_out(target, profile)


@router.post("/assignment/redistribute")
async def redistribute(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    from app.services.assignment import redistribute as redistribute_service

    reassigned = await redistribute_service(db, by_user=user.id)
    return {"reassigned": reassigned}


async def _get_user(db: DbSession, user_id: int) -> User:
    target = await db.get(User, user_id)
    if target is None:
        raise ProblemError(404, "not_found", entity="user")
    return target
