"""Reparto por menor cartera activa (`docs/04` §3, hito 1 de `docs/09` §3).

- La carga se mide por **empresas activas** (`prospecto`, `en_gestion`,
  `cliente`); `descartada` no cuenta (`docs/12` §2).
- El empate se resuelve con el cursor rotativo persistente: se prefiere al
  ejecutivo menos recientemente seleccionado.
- La asignación se serializa en PostgreSQL (candado de transacción).
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.assignment.service import choose_executive
from app.modules.companies.models import Company
from app.modules.imports.service import confirm_import, preview_import
from tests.conftest import make_engine, seed_company, seed_user


async def _executives(db: AsyncSession, count: int) -> list[int]:
    return [
        await seed_user(
            db,
            email=f"ejecutivo-{index}@emc.com",
            password="***",
            role="ejecutivo",
            whatsapp=f"+5917000000{index}",
        )
        for index in range(1, count + 1)
    ]


async def _admin(db: AsyncSession) -> int:
    return await seed_user(db, email="admin-asignacion@emc.com", password="***", role="admin")


async def test_reparto_por_menor_cartera_activa(db: AsyncSession) -> None:
    """La fila va al ejecutivo con menos empresas activas (`docs/04` §3)."""
    menor, mayor = await _executives(db, 2)
    await seed_company(db, f"Empresa de {menor}", owner=menor)
    for index in range(1, 4):
        await seed_company(db, f"Empresa de {mayor} #{index}", owner=mayor)

    elegido = await choose_executive(db)
    assert elegido == menor


async def test_descartada_no_cuenta_como_cartera(db: AsyncSession) -> None:
    """`descartada` queda fuera del reparto (`docs/12` §2)."""
    con_descartadas, sin_descartadas = await _executives(db, 2)
    for index in range(1, 3):
        company_id = await seed_company(db, f"Descartada {index}", owner=con_descartadas)
        company = await db.get(Company, company_id)
        assert company is not None
        company.status = "descartada"
    await seed_company(db, "Activa única", owner=con_descartadas)
    for index in range(1, 3):
        await seed_company(db, f"Activa ajena {index}", owner=sin_descartadas)
    await db.commit()

    # Con descartadas contadas ganaría `sin_descartadas` (3 frente a 2).
    assert await choose_executive(db) == con_descartadas


async def test_empate_por_cursor_rotativo(db: AsyncSession) -> None:
    """El empate se resuelve con el menos recientemente seleccionado."""
    primero, segundo, tercero = await _executives(db, 3)
    await seed_company(db, "Uno", owner=primero)
    await seed_company(db, "Dos", owner=segundo)
    await seed_company(db, "Tres", owner=tercero)

    # Carteras iguales: gana el que hace más tiempo que no recibe una empresa.
    assert await choose_executive(db) == primero

    # `primero` recibe la siguiente y deja el empate entre los otros dos:
    # vuelve a decidir el cursor rotativo.
    await seed_company(db, "Nueva del primero", owner=primero)
    assert await choose_executive(db) == segundo


async def test_asignaciones_concurrentes_no_acumulan_cartera(db: AsyncSession) -> None:
    """Con cuatro cargas simultáneas cada fila va a un ejecutivo distinto."""
    candidatos = await _executives(db, 4)
    admin = await _admin(db)
    engine = make_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def importar(index: int) -> None:
        async with session_factory() as session:
            import_row = await preview_import(
                session, user_id=admin, filename=f"carga-{index}.csv",
                rows=[{"legal_name": f"Concurrente {index}", "country": "Bolivia"}],
            )
            await confirm_import(
                session, import_row, actor_user_id=admin, assignment_mode="equitativa"
            )

    try:
        await asyncio.gather(*[importar(index) for index in range(1, 5)])
    finally:
        await engine.dispose()

    empresas = list((await db.execute(select(Company))).scalars())
    assert len(empresas) == 4
    por_ejecutivo = {candidato: 0 for candidato in candidatos}
    for company in empresas:
        assert company.owner_executive_id in por_ejecutivo
        por_ejecutivo[company.owner_executive_id] += 1
    assert sorted(por_ejecutivo.values()) == [1, 1, 1, 1]
