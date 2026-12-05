"""Duplicados (`docs/04` §4): señales y candidatos; nunca se fusiona automáticamente.

Señales: correo exacto, teléfono/WhatsApp normalizado, razón social normalizada,
similitud `pg_trgm` > 0,85 y NIT.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company, Contact
from app.modules.duplicates.models import DuplicateCandidate
from app.modules.companies.repository import normalize_phone

SIMILARITY_THRESHOLD = Decimal("0.85")

Match = tuple[int, Decimal | None, dict[str, Any]]


def _now() -> datetime:
    return datetime.now(UTC)


async def find_duplicate_signals(
    db: AsyncSession,
    *,
    legal_name: str,
    normalized_name: str,
    tax_id: str | None,
    emails: list[str],
    phones: list[str],
    exclude_company_ids: set[int] | None = None,
) -> list[Match]:
    """Candidatos duplicados de una empresa nueva frente a las existentes."""
    exclude = exclude_company_ids or set()
    signals_by_company: dict[int, dict[str, Any]] = {}

    def add_signal(company_id: int, kind: str, value: object, score: Decimal) -> None:
        if company_id in exclude:
            return
        entry = signals_by_company.setdefault(company_id, {"signals": [], "score": Decimal("0")})
        entry["signals"].append({kind: value})
        entry["score"] = max(entry["score"], score)

    # 1) razón social normalizada exacta
    exact = await db.execute(
        select(Company).where(Company.normalized_name == normalized_name)
    )
    for company in exact.scalars():
        add_signal(company.id, "nombre_normalizado", normalized_name, Decimal("1.0"))

    # 2) similitud de nombre (pg_trgm)
    similar = await db.execute(
        select(Company.id, text("similarity(companies.normalized_name, :name)")).where(
            Company.normalized_name != normalized_name
        ),
        {"name": normalized_name},
    )
    for row in similar.all():
        values: tuple[Any, ...] = tuple(row)
        score = values[1]
        if score is not None and Decimal(str(score)) > SIMILARITY_THRESHOLD:
            add_signal(int(values[0]), "nombre_similar", float(score), Decimal(str(score)))

    # 3) correo exacto
    clean_emails = {e.lower() for e in emails if e}
    if clean_emails:
        rows = await db.execute(select(Contact.company_id, Contact.email))
        for row in rows.all():
            email_row: tuple[Any, ...] = tuple(row)
            email = email_row[1]
            if email and str(email).lower() in clean_emails:
                add_signal(int(email_row[0]), "correo", email, Decimal("0.95"))

    # 4) teléfono / WhatsApp normalizado
    clean_phones = {p for p in (normalize_phone(x) for x in phones) if p}
    if clean_phones:
        rows = await db.execute(
            select(Contact.company_id, Contact.whatsapp_e164, Contact.phone)
        )
        for row in rows.all():
            phone_row: tuple[Any, ...] = tuple(row)
            for candidate in (normalize_phone(phone_row[1]), normalize_phone(phone_row[2])):
                if candidate and candidate in clean_phones:
                    add_signal(int(phone_row[0]), "telefono", candidate, Decimal("0.9"))

    # 5) NIT
    if tax_id:
        rows = await db.execute(select(Company.id).where(Company.tax_id == tax_id))
        for row in rows.all():
            add_signal(int(row[0]), "nit", tax_id, Decimal("0.95"))

    return [
        (company_id, data["score"], {"signals": data["signals"]})
        for company_id, data in signals_by_company.items()
    ]


async def register_company_candidates(
    db: AsyncSession, company: Company
) -> list[Match]:
    """Detecta los duplicados de una empresa recién creada y registra los
    candidatos (`docs/04` §4). Lo usan la carga de empresas y la venta directa
    (`docs/05` §3.7: «avisa de duplicados»). Nunca se fusiona automáticamente."""
    contacts = (
        await db.execute(select(Contact).where(Contact.company_id == company.id))
    ).scalars()
    matches = await find_duplicate_signals(
        db,
        legal_name=company.legal_name,
        normalized_name=company.normalized_name,
        tax_id=company.tax_id,
        emails=[c.email for c in contacts if c.email],
        phones=[p for c in contacts for p in (c.whatsapp_e164, c.phone) if p],
        exclude_company_ids={company.id},
    )
    if matches:
        await register_candidates(db, company_a=company.id, matches=matches)
    return matches


async def register_candidates(
    db: AsyncSession,
    *,
    company_a: int,
    matches: list[Match],
    status: str = "pendiente",
) -> list[DuplicateCandidate]:
    """Registra los pares candidatos; se decide en el panel del administrador."""
    created: list[DuplicateCandidate] = []
    for company_b, score, signals in matches:
        if company_b == company_a:
            continue
        candidate = DuplicateCandidate(
            company_a=min(company_a, company_b),
            company_b=max(company_a, company_b),
            score=score if score is not None else Decimal("0"),
            signals=json.loads(json.dumps(signals, default=str)),
            status=status,
        )
        db.add(candidate)
        created.append(candidate)
    await db.flush()
    return created
