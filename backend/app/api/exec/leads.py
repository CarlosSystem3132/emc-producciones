"""Oportunidades del ejecutivo (`docs/04` §6.4): seguimiento por etapas."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api import actions, serializers
from app.api.deps import DbSession, require_roles
from app.models import Activity, Lead, User
from app.pagination import page_dict, paginate
from app.repositories import scope
from app.schemas.commercial import ActivityCreate, Discard, LeadPatch, StageChange

router = APIRouter(prefix="/v1/exec", tags=["exec-oportunidades"])

ExecUser = Depends(require_roles("ejecutivo", "admin"))


@router.get("/leads")
async def list_leads(
    db: DbSession,
    user: User = ExecUser,
    stage: str | None = Query(None),
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    stmt = scope.leads(user, select(Lead))
    if stage is not None:
        stmt = stmt.where(Lead.stage == stage)
    rows, next_cursor = await paginate(db, stmt, Lead, cursor, limit)
    return page_dict([serializers.lead_out(lead) for lead in rows], next_cursor)


@router.get("/leads/{lead_id}")
async def get_lead(lead_id: int, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    lead = await actions.get_lead_or_404(db, user, lead_id)
    return serializers.lead_out(lead)


@router.patch("/leads/{lead_id}")
async def patch_lead(
    lead_id: int, payload: LeadPatch, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await actions.patch_lead(db, user, lead_id, payload.model_dump(exclude_none=True))
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/activities", status_code=201)
async def add_activity(
    lead_id: int, payload: ActivityCreate, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    activity = await actions.add_activity(db, user, lead_id, payload.model_dump())
    return serializers.activity_out(activity)


@router.post("/leads/{lead_id}/first-contact")
async def first_contact(lead_id: int, db: DbSession, user: User = ExecUser) -> dict[str, Any]:
    lead = await actions.first_contact(db, user, lead_id)
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/stage")
async def change_stage(
    lead_id: int, payload: StageChange, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await actions.change_stage(db, user, lead_id, payload.stage, payload.reason)
    return serializers.lead_out(lead)


@router.post("/leads/{lead_id}/discard")
async def discard(
    lead_id: int, payload: Discard, db: DbSession, user: User = ExecUser
) -> dict[str, Any]:
    lead = await actions.discard_lead(db, user, lead_id, payload.reason)
    return serializers.lead_out(lead)


@router.get("/leads/{lead_id}/activities")
async def list_activities(
    lead_id: int,
    db: DbSession,
    user: User = ExecUser,
    cursor: int | None = Query(None),
    limit: int | None = Query(None),
) -> dict[str, Any]:
    lead = await actions.get_lead_or_404(db, user, lead_id)
    stmt = scope.activities(user, select(Activity).where(Activity.lead_id == lead.id))
    rows, next_cursor = await paginate(db, stmt, Activity, cursor, limit)
    return page_dict([serializers.activity_out(a) for a in rows], next_cursor)
