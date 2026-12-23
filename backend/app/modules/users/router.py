"""Rutas HTTP del módulo `users` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.leads.models import Lead
from app.modules.users import service as users_admin
from app.modules.users.models import ExecutiveProfile, User
from app.modules.users.schemas import (
    ExecutiveProfilePatch,
    ExecutiveSelfPatch,
    UserCreate,
    UserPatch,
    executive_out,
    user_out,
)

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-usuarios"])

exec_router = APIRouter(prefix="/v1/exec", tags=["exec-usuarios"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/users")
async def admin_list_users(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(User), User, cursor, limit)
    return page_dict([user_out(u) for u in rows], next_cursor)


@admin_router.post("/users", status_code=201)
async def admin_create_user(payload: UserCreate, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    created = await users_admin.create_user(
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
        experience=payload.experience,
        sales_goal=payload.sales_goal,
        status=payload.status,
    )
    return user_out(created)


@admin_router.patch("/users/{user_id}")
async def admin_patch_user(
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
    return user_out(target)


@admin_router.post("/users/{user_id}/block")
async def admin_block_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="bloqueado", actor_user_id=user.id)
    return user_out(target)


@admin_router.post("/users/{user_id}/unblock")
async def admin_unblock_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="activo", actor_user_id=user.id)
    return user_out(target)


@admin_router.post("/users/{user_id}/deactivate")
async def admin_deactivate_user(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    await users_admin.set_user_status(db, target, status="inactivo", actor_user_id=user.id)
    return user_out(target)


@admin_router.post("/users/{user_id}/reset-password")
async def admin_reset_password(user_id: int, db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    target = await _get_user(db, user_id)
    new_password = await users_admin.reset_password(db, target, actor_user_id=user.id)
    return {**user_out(target), "new_password": new_password}


@admin_router.get("/executives")
async def admin_list_executives(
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
        items.append(executive_out(executive, profile, int(load_row.scalar_one())))
    return page_dict(items, next_cursor)


@admin_router.patch("/executives/{user_id}/profile")
async def admin_patch_executive_profile(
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
    return executive_out(target, profile)

async def _get_user(db: DbSession, user_id: int) -> User:
    target = await db.get(User, user_id)
    if target is None:
        raise ProblemError(404, "not_found", entity="user")
    return target

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@exec_router.get("/profile")
async def exec_get_profile(db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    profile = await db.get(ExecutiveProfile, user.id)
    return executive_out(user, profile)


@exec_router.put("/profile")
async def exec_put_profile(
    payload: ExecutiveSelfPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    """Autoperfil: WhatsApp y asignaciones solo los confirma el administrador
    (`docs/03` §4.5)."""
    if user.role != "ejecutivo":
        raise ProblemError(403, "forbidden_role")
    profile = await db.get(ExecutiveProfile, user.id)
    if profile is None:
        profile = ExecutiveProfile(user_id=user.id, display_name=user.full_name)
        db.add(profile)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(profile, field, value)
    await db.commit()
    return executive_out(user, profile)
