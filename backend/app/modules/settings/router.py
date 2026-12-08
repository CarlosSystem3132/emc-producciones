"""Rutas HTTP del módulo `settings` (`docs/04` §6).

Se monta desde `app.main` con el prefijo de rol; la lógica vive en `service.py`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import DbSession, require_roles
from app.core.errors import ProblemError
from app.core.pagination import page_dict, paginate
from app.modules.audit import service as audit_service
from app.modules.companies.models import Rubro
from app.modules.companies.schemas import rubro_out
from app.modules.settings import service as settings_service
from app.modules.settings.models import Event
from app.modules.settings.schemas import EventPut, RubroCreate, RubroPatch, SettingsPut
from app.modules.users.models import User

admin_router = APIRouter(prefix="/v1/admin", tags=["admin-ajustes"])


AdminUser = Depends(require_roles("admin"))


@admin_router.get("/settings/{key}")
async def admin_get_setting(
    key: str,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    return {"key": key, "value": await settings_service.get_setting(db, key)}


@admin_router.put("/settings/{key}")
async def admin_put_setting(
    key: str, payload: SettingsPut, db: DbSession, user: User = AdminUser
) -> dict[str, Any]:
    value = await settings_service.put_setting(db, key, payload.value, user.id)
    audit_service.record(
        db, action="ajuste_actualizado", entity="setting", entity_id=key,
        actor_user_id=user.id, diff={"value": str(payload.value)},
    )
    await db.commit()
    return {"key": key, "value": value}


@admin_router.get("/event")
async def admin_get_event(db: DbSession, user: User = AdminUser) -> dict[str, Any]:
    event = (await db.execute(select(Event).order_by(Event.id))).scalars().first()
    if event is None:
        return {"name": None, "event_date": None, "venue": None, "goals": None}
    return {
        "id": event.id, "name": event.name, "event_date": event.event_date,
        "venue": event.venue, "goals": event.goals,
    }


@admin_router.put("/event")
async def admin_put_event(
    payload: EventPut,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    event = (await db.execute(select(Event).order_by(Event.id))).scalars().first()
    if event is None:
        event = Event(name=payload.name)
        db.add(event)
    event.name = payload.name
    event.event_date = payload.event_date
    event.venue = payload.venue
    event.goals = payload.goals
    await db.commit()
    return {
        "id": event.id, "name": event.name, "event_date": event.event_date,
        "venue": event.venue, "goals": event.goals,
    }


@admin_router.get("/rubros")
async def admin_list_rubros(
    db: DbSession,
    user: User = AdminUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    rows, next_cursor = await paginate(db, select(Rubro), Rubro, cursor, limit)
    return page_dict([rubro_out(r) for r in rows], next_cursor)


@admin_router.post("/rubros", status_code=201)
async def admin_create_rubro(
    payload: RubroCreate,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    if (await db.execute(select(Rubro).where(Rubro.name == payload.name))).scalar_one_or_none():
        raise ProblemError(409, "conflict", reason="rubro_exists")
    rubro = Rubro(**payload.model_dump())
    db.add(rubro)
    await db.commit()
    return rubro_out(rubro)


@admin_router.patch("/rubros/{rubro_id}")
async def admin_update_rubro(
    rubro_id: int,
    payload: RubroPatch,
    db: DbSession,
    user: User = AdminUser,
) -> dict[str, Any]:
    """Edita, reordena o desactiva un rubro (`docs/03` §3.12)."""
    rubro = await db.get(Rubro, rubro_id)
    if rubro is None:
        raise ProblemError(404, "not_found", entity="rubro")
    data = payload.model_dump(exclude_unset=True)
    new_name = data.get("name")
    if new_name and new_name != rubro.name:
        existing = (
            await db.execute(select(Rubro).where(Rubro.name == new_name))
        ).scalar_one_or_none()
        if existing is not None:
            raise ProblemError(409, "conflict", reason="rubro_exists")
    for field, value in data.items():
        setattr(rubro, field, value)
    audit_service.record(
        db,
        action="rubro_actualizado",
        entity="rubro",
        entity_id=rubro.id,
        actor_user_id=user.id,
        diff=data,
    )
    await db.commit()
    return rubro_out(rubro)


# ------------------------------- público (`docs/04` §6.1) -------------------------------

public_router = APIRouter(prefix="/v1/public", tags=["publico-evento"])


@public_router.get("/event")
async def public_event(db: DbSession) -> dict[str, Any]:
    """Datos públicos del evento (`docs/04` §1.1, tabla `events`).

    Incluye además los ajustes que el sitio público necesita para sus formularios
    (`docs/03` §1.1 y §1.2): máximo de stands por solicitud (`hold.max_stands`) y el
    aviso de datos (`legal.texts.aviso_datos`) que el administrador configura.
    """
    from app.modules.settings.models import Event

    event = (await db.execute(select(Event).order_by(Event.id).limit(1))).scalar_one_or_none()
    max_stands = await settings_service.get_setting(db, "hold.max_stands")
    legal_texts = await settings_service.get_setting(db, "legal.texts") or {}
    payload: dict[str, Any] = {
        "name": "",
        "event_date": None,
        "venue": "",
        "goals": {},
        "limits": {
            "max_stands_per_request": max_stands if isinstance(max_stands, int) else 3,
        },
        "aviso_datos": (
            legal_texts.get("aviso_datos", "")
            if isinstance(legal_texts, dict)
            else ""
        ),
    }
    if event is not None:
        payload.update(
            {
                "name": event.name,
                "event_date": event.event_date,
                "venue": event.venue,
                "goals": event.goals or {},
            }
        )
    return payload


@public_router.get("/rubros")
async def public_rubros(db: DbSession) -> dict[str, Any]:
    """Rubros activos para el formulario público; no expone ajustes internos."""
    rows = (
        await db.execute(
            select(Rubro).where(Rubro.active.is_(True)).order_by(Rubro.priority, Rubro.name)
        )
    ).scalars().all()
    return {"items": [{"id": row.id, "name": row.name} for row in rows]}
