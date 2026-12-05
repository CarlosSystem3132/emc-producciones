"""Serializadores de respuesta de la API (`docs/04` §6)."""

from __future__ import annotations

from typing import Any

from app.models import (
    Activity,
    AssignmentHistory,
    AuditLog,
    Company,
    Contact,
    DuplicateCandidate,
    Import,
    Lead,
    LeadItem,
    Package,
    Reservation,
    Rubro,
    Stand,
    StandEvent,
    User,
    Zone,
)
from app.services.stands import public_status


def user_out(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "status": user.status,
        "must_change_password": user.must_change_password,
        "last_login_at": user.last_login_at,
    }


def executive_out(user: User, profile: Any, load: int | None = None) -> dict[str, Any]:
    data = user_out(user)
    data["profile"] = (
        {
            "display_name": profile.display_name,
            "job_title": profile.job_title,
            "experience": profile.experience,
            "whatsapp_e164": profile.whatsapp_e164,
            "public_email": profile.public_email,
            "avatar_key": profile.avatar_key,
            "accepts_assignments": profile.accepts_assignments,
            "sales_goal": profile.sales_goal,
        }
        if profile is not None
        else None
    )
    if load is not None:
        data["load"] = load
    return data


def zone_out(zone: Zone) -> dict[str, Any]:
    return {"id": zone.id, "name": zone.name}


def stand_out(stand: Stand) -> dict[str, Any]:
    return {
        "id": stand.id,
        "code": stand.code,
        "zone_id": stand.zone_id,
        "type": stand.type,
        "area_m2": stand.area_m2,
        "price_per_m2": stand.price_per_m2,
        "currency": stand.currency,
        "status": stand.status,
        "public_status": public_status(stand),
        "enabled": stand.enabled,
        "hold_expires_at": stand.hold_expires_at,
        "held_by_lead_id": stand.held_by_lead_id,
        "map_ref": stand.map_ref,
        "notes": stand.notes,
        "updated_at": stand.updated_at,
    }


def package_out(package: Package) -> dict[str, Any]:
    return {
        "id": package.id,
        "name": package.name,
        "price": package.price,
        "currency": package.currency,
        "benefits": package.benefits,
        "applies_to": package.applies_to,
        "active": package.active,
        "sort_order": package.sort_order,
    }


def stand_event_out(event: StandEvent) -> dict[str, Any]:
    return {
        "id": event.id,
        "stand_id": event.stand_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "actor_kind": event.actor_kind,
        "actor_id": event.actor_id,
        "lead_id": event.lead_id,
        "reason": event.reason,
        "created_at": event.created_at,
    }


def contact_out(contact: Contact) -> dict[str, Any]:
    return {
        "id": contact.id,
        "company_id": contact.company_id,
        "full_name": contact.full_name,
        "position": contact.position,
        "email": contact.email,
        "whatsapp_e164": contact.whatsapp_e164,
        "phone": contact.phone,
        "is_primary": contact.is_primary,
        "email_valid": contact.email_valid,
    }


def company_out(company: Company, seguimiento: str | None = None) -> dict[str, Any]:
    return {
        "id": company.id,
        "legal_name": company.legal_name,
        "normalized_name": company.normalized_name,
        "rubro_id": company.rubro_id,
        "country": company.country,
        "department": company.department,
        "city": company.city,
        "tax_id": company.tax_id,
        "website": company.website,
        "social": company.social,
        "origin": company.origin,
        "owner_executive_id": company.owner_executive_id,
        "contact_status": company.contact_status,
        "do_not_contact": company.do_not_contact,
        "status": company.status,
        "invited_at": company.invited_at,
        "created_by": company.created_by,
        "seguimiento": seguimiento,
    }


def lead_out(lead: Lead) -> dict[str, Any]:
    return {
        "id": lead.id,
        "code": lead.code,
        "company_id": lead.company_id,
        "contact_id": lead.contact_id,
        "executive_id": lead.executive_id,
        "stage": lead.stage,
        "origin": lead.origin,
        "message": lead.message,
        "first_contact_at": lead.first_contact_at,
        "last_activity_at": lead.last_activity_at,
        "next_action_at": lead.next_action_at,
        "discard_reason": lead.discard_reason,
    }


def lead_item_out(item: LeadItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "lead_id": item.lead_id,
        "stand_id": item.stand_id,
        "package_id": item.package_id,
        "list_price": item.list_price,
        "final_price": item.final_price,
        "discount_pct": item.discount_pct,
        "price_snapshot": item.price_snapshot,
    }


def activity_out(activity: Activity) -> dict[str, Any]:
    return {
        "id": activity.id,
        "lead_id": activity.lead_id,
        "company_id": activity.company_id,
        "user_id": activity.user_id,
        "type": activity.type,
        "summary": activity.summary,
        "occurred_at": activity.occurred_at,
        "next_action_at": activity.next_action_at,
    }


def reservation_out(reservation: Reservation) -> dict[str, Any]:
    return {
        "id": reservation.id,
        "lead_id": reservation.lead_id,
        "stand_id": reservation.stand_id,
        "package_id": reservation.package_id,
        "executive_id": reservation.executive_id,
        "status": reservation.status,
        "reserved_at": reservation.reserved_at,
        "sold_at": reservation.sold_at,
        "total_amount": reservation.total_amount,
        "advance_amount": reservation.advance_amount,
        "currency": reservation.currency,
        "proof_key": reservation.proof_key,
        "contract_key": reservation.contract_key,
        "price_snapshot": reservation.price_snapshot,
        "notes": reservation.notes,
    }


def assignment_out(entry: AssignmentHistory) -> dict[str, Any]:
    return {
        "id": entry.id,
        "lead_id": entry.lead_id,
        "from_executive": entry.from_executive,
        "to_executive": entry.to_executive,
        "reason": entry.reason,
        "by_user": entry.by_user,
    }


def duplicate_out(candidate: DuplicateCandidate) -> dict[str, Any]:
    return {
        "id": candidate.id,
        "company_a": candidate.company_a,
        "company_b": candidate.company_b,
        "score": candidate.score,
        "signals": candidate.signals,
        "status": candidate.status,
        "resolved_by": candidate.resolved_by,
        "resolved_at": candidate.resolved_at,
    }


def import_out(import_row: Import) -> dict[str, Any]:
    return {
        "id": import_row.id,
        "user_id": import_row.user_id,
        "filename": import_row.filename,
        "total": import_row.total,
        "ok": import_row.ok,
        "duplicates": import_row.duplicates,
        "errors": import_row.errors,
        "status": import_row.status,
    }


def audit_out(entry: AuditLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "actor_user_id": entry.actor_user_id,
        "actor_kind": entry.actor_kind,
        "action": entry.action,
        "entity": entry.entity,
        "entity_id": entry.entity_id,
        "diff": entry.diff,
        "ip": entry.ip,
        "created_at": entry.created_at,
    }


def rubro_out(rubro: Rubro) -> dict[str, Any]:
    return {
        "id": rubro.id,
        "name": rubro.name,
        "priority": rubro.priority,
        "active": rubro.active,
    }
