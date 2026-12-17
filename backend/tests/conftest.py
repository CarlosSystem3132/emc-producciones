"""Fixtures de prueba: base PostgreSQL real y cliente HTTP sobre la app.

La base de prueba se toma de `DATABASE_URL`; las migraciones de Alembic se
aplican al inicio para validar también el camino de despliegue (`docs/09`).
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

# Deben definirse antes de importar `app` (la configuración se lee al arrancar).
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://emc:emc@127.0.0.1:55432/emc_test")
os.environ.setdefault("JWT_SECRET", "secreto-de-pruebas-solo-en-entorno-de-test")
os.environ.setdefault("INTERNAL_API_KEY", "clave-interna-de-pruebas")
os.environ.setdefault("REFRESH_COOKIE_SECURE", "false")

import httpx
import pytest
import pytest_asyncio
from alembic.config import Config as AlembicConfig
from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from app.core import security as app_security
from app.core.db import get_db
from app.core.security import hash_password
from app.main import app
from app.modules.leads.models import Lead
from app.modules.packages.models import Package
from app.modules.stands.models import Stand, Zone
from app.modules.users.models import ROLE_ADMIN, ROLE_EJECUTIVO, STATUS_ACTIVO, ExecutiveProfile, User

# Argon2id con parámetros ligeros SOLO en pruebas: la lógica es la misma y el
# coste de hashing por defecto haría la suite intolerablemente lenta.
app_security._password_hasher = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_URL = os.environ["DATABASE_URL"]
ADMIN_EMAIL = "admin@emcproducciones.com.bo"
ADMIN_PASSWORD = "***"
EXEC_EMAIL = "ejecutivo@emcproducciones.com.bo"
EXEC_PASSWORD = "***"

TABLES = (
    "chat_messages", "conversations", "faq_items",
    "automation_runs", "notifications", "outbound_messages", "inbound_messages", "documents",
    "template_versions", "templates", "layouts",
    "suppression_list", "import_rows", "imports", "duplicate_candidates",
    "assignment_history", "reservations", "activities", "lead_items", "leads",
    "idempotency_keys", "contacts", "companies", "rubros",
    "stand_events", "packages", "stands", "zones",
    "audit_log", "organization_settings", "sender_accounts", "events",
    "executive_profiles", "password_reset_tokens", "refresh_tokens", "users",
)


@pytest.fixture(scope="session", autouse=True)
def apply_migrations() -> None:
    """Aplica las migraciones de Alembic sobre la base de prueba."""
    cfg = AlembicConfig(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    command.upgrade(cfg, "head")


def make_engine() -> AsyncEngine:
    return create_async_engine(DATABASE_URL, pool_pre_ping=True)


@pytest_asyncio.fixture
async def db() -> AsyncIterator[AsyncSession]:
    engine = make_engine()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        await session.execute(
            text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
        )
        await session.commit()
        yield session
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def seed_negotiation_minutes(db: AsyncSession) -> None:
    """Configura `negotiation.minutes` como haría el administrador (`docs/12` DEC-01).

    El plazo no tiene valor productivo supuesto: sin él la API rechaza iniciar
    negociación y reservar (`docs/08` §11.3). La suite lo fija para operar; la prueba
    que verifica el rechazo lo restablece explícitamente.
    """
    from app.modules.settings.service import put_setting

    await put_setting(db, "negotiation.minutes", 30, updated_by=None)


@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


async def seed_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    role: str,
    full_name: str = "Usuario de prueba",
    whatsapp: str | None = None,
    accepts_assignments: bool = True,
) -> int:
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        status=STATUS_ACTIVO,
    )
    db.add(user)
    await db.flush()
    if role == ROLE_EJECUTIVO:
        db.add(
            ExecutiveProfile(
                user_id=user.id,
                display_name=full_name,
                whatsapp_e164=whatsapp,
                accepts_assignments=accepts_assignments,
            )
        )
    await db.commit()
    return user.id


@pytest_asyncio.fixture
async def seed_users(db: AsyncSession) -> dict[str, int]:
    """Administrador y ejecutivo básicos (compatibilidad con Fase 0)."""
    admin = await seed_user(db, email=ADMIN_EMAIL, password=ADMIN_PASSWORD, role=ROLE_ADMIN)
    ejecutivo = await seed_user(
        db, email=EXEC_EMAIL, password=EXEC_PASSWORD, role=ROLE_EJECUTIVO, whatsapp="+59170000001"
    )
    return {"admin": admin, "ejecutivo": ejecutivo}


async def login(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post("/v1/auth/login", json={"email": email, "password": password})


async def auth_headers(client: httpx.AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await login(client, email, password)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def make_seed_catalog(db: AsyncSession) -> dict[str, int]:
    """Crea catálogo mínimo para los tests que usan la sesión directamente."""
    zone = Zone(name="norte")
    db.add(zone)
    await db.flush()
    stand_a = Stand(
        code="A-01", zone_id=zone.id, type="interior", area_m2=Decimal("9"),
        price_per_m2=Decimal("100"), currency="$us", enabled=True,
        updated_at=datetime.now(UTC),
    )
    stand_b = Stand(
        code="A-02", zone_id=zone.id, type="interior", area_m2=Decimal("9"),
        price_per_m2=Decimal("100"), currency="$us", enabled=True,
        updated_at=datetime.now(UTC),
    )
    db.add_all([stand_a, stand_b])
    await db.flush()
    package = Package(
        name="Oro", price=Decimal("2500"), currency="$us",
        benefits=["Logo"], applies_to="ambos", active=True, sort_order=1,
    )
    db.add(package)
    await db.commit()
    return {"zone": zone.id, "stand_a": stand_a.id, "stand_b": stand_b.id, "package": package.id}


@pytest_asyncio.fixture
async def seed_catalog(db: AsyncSession) -> dict[str, int]:
    """Fixture de catálogo para los tests de cliente HTTP."""
    return await make_seed_catalog(db)


async def seed_company(
    db: AsyncSession, legal_name: str, owner: int | None = None, **kw: Any
) -> int:
    from app.modules.companies.repository import create_company

    company = await create_company(
        db,
        legal_name=legal_name,
        country=kw.get("country", "Bolivia"),
        origin=kw.get("origin", "carga_admin"),
        created_by=kw.get("created_by"),
        owner_executive_id=owner,
        contact=kw.get("contact"),
        tax_id=kw.get("tax_id"),
    )
    await db.commit()
    return company.id


async def seed_lead(db: AsyncSession, company_id: int, executive_id: int | None = None) -> Lead:
    """Crea una oportunidad para la empresa indicada (helper común de las fases 1 y 2)."""
    from app.modules.companies.models import Company
    from app.modules.leads.service import create_lead

    company = await db.get(Company, company_id)
    assert company is not None
    return await create_lead(
        db, company=company, contact=None, origin="web", message=None, executive_id=executive_id
    )


async def make_refresh_for(db: AsyncSession, user_id: int) -> str:
    """Crea un refresh válido directamente y devuelve el token crudo."""
    from app.modules.auth.service import issue_tokens

    user = await db.get(User, user_id)
    assert user is not None
    _access, _expires, raw = await issue_tokens(db, user, "pytest", "127.0.0.1")
    return raw
