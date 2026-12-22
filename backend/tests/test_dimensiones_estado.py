"""Tres dimensiones de estado de la empresa (verificación y corrección de estados).

Corrige el error de lógica de los estados unificados: cada dimensión se deriva por
separado (`docs/03` §0) y no se mezclan.

- **Venta**: proceso comercial (`en_prospeccion`, `reservado`, `en_negociacion`,
  `vendido`, `descartado`).
- **Informativo**: tipos de documento alcanzados (badges automáticos).
- **Seguimiento**: actividades de la línea de tiempo de la negociación.

Cubre también la propagación del ejecutivo (E3) y el registro de actividades al
concretar una venta (E4).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company
from app.modules.companies.states import (
    SALE_EN_PROSPECCION,
    SALE_VENDIDO,
    compute_company_states,
)
from app.modules.leads.models import Activity
from app.modules.reservations.service import direct_sale
from app.modules.users.models import User
from tests.conftest import seed_company, seed_lead


@pytest.mark.asyncio
async def test_tres_dimensiones_vacias_sin_actividad(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Empresa sin documentos ni actividades: venta en prospección, informativo
    vacío y cero actividades."""
    cid = await seed_company(db, "Dimensiones ACME", owner=seed_users["ejecutivo"])
    company = await db.get(Company, cid)
    states = await compute_company_states(db, [company])
    st = states[cid]
    assert st["sale_state"] == SALE_EN_PROSPECCION
    assert st["informative"] == []
    assert st["seguimiento"]["activities_count"] == 0


@pytest.mark.asyncio
async def test_informativo_y_seguimiento_independientes(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """El badge «Invitación» (informativo) y las actividades (seguimiento) se
    derivan por separado y no alteran el estado de venta."""
    cid = await seed_company(db, "Informativo ACME")
    company = await db.get(Company, cid)
    assert company is not None
    company.invited_at = datetime.now(UTC)
    db.add(
        Activity(
            company_id=cid,
            lead_id=None,
            user_id=None,
            type="correo",
            summary="Invitación comercial enviada",
            occurred_at=datetime.now(UTC),
        )
    )
    await db.commit()

    states = await compute_company_states(db, [company])
    st = states[cid]
    assert "invitacion" in st["informative"]
    assert st["seguimiento"]["activities_count"] == 1
    # El informativo/seguimiento no cambian la venta.
    assert st["sale_state"] == SALE_EN_PROSPECCION


@pytest.mark.asyncio
async def test_ejecutivo_se_propaga_a_la_oportunidad(
    db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """E3: la oportunidad hereda el ejecutivo propietario de la empresa, para que
    Empresas, Oportunidades, Reservas y Ventas muestren el mismo ejecutivo."""
    owner = seed_users["ejecutivo"]
    cid = await seed_company(db, "Propaga ACME", owner=owner)
    lead = await seed_lead(db, cid, executive_id=None)
    assert lead.executive_id == owner


@pytest.mark.asyncio
async def test_venta_directa_registra_actividad_y_venta(
    db: AsyncSession, seed_users: dict[str, int], seed_catalog: dict[str, int]
) -> None:
    """E4: una venta directa deja una actividad en el seguimiento y la dimensión
    Venta de la empresa pasa a «vendido»."""
    actor = await db.get(User, seed_users["admin"])
    assert actor is not None
    cid = await seed_company(db, "Venta ACME", owner=seed_users["ejecutivo"])

    lead, _reservation, _stand_ids = await direct_sale(
        db,
        actor=actor,
        company_id=cid,
        company_data=None,
        items=[
            {
                "stand_id": seed_catalog["stand_a"],
                "package_id": None,
                "discount_pct": Decimal("0"),
                "final_price": Decimal("882"),
            }
        ],
        executive_id=seed_users["ejecutivo"],
        total_amount=Decimal("882"),
        advance_amount=None,
        currency="$us",
        sale_date=None,
        proof_key=None,
        contract_key=None,
        notes=None,
        exec_max_pct=Decimal("0"),
    )
    assert lead.stage == "vendido"

    # E4: la venta aparece en la línea de tiempo (dimensión Seguimiento).
    acts = (
        (await db.execute(select(Activity).where(Activity.company_id == cid))).scalars().all()
    )
    assert any("Venta" in (a.summary or "") for a in acts)

    # La dimensión Venta de la empresa queda «vendido».
    company = await db.get(Company, cid)
    states = await compute_company_states(db, [company])
    assert states[cid]["sale_state"] == SALE_VENDIDO
