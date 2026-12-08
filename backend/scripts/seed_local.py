"""Carga catálogo oficial y usuarios ficticios en una base local vacía."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
from datetime import UTC, datetime
from decimal import Decimal
from urllib.parse import urlsplit

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.security import hash_password
from app.modules.audit.service import record_system
from app.modules.companies.models import Rubro
from app.modules.packages.models import Package
from app.modules.settings.models import OrganizationSettings, SenderAccount
from app.modules.stands.models import Stand, StandEvent, Zone
from app.modules.users.models import ExecutiveProfile, User
from app.modules.users.service import create_user

STAND_COUNT = 52
LOCAL_RUBROS = (
    "Urbanizaciones",
    "Inmobiliarias",
    "Constructoras",
    "Bancos",
    "Proveedores",
    "Fabricantes de maquinaria pesada",
    "Distribuidores de maquinaria pesada",
    "Importadoras",
    "Emprendedores",
    "Otro",
)
RESERVED_SLOTS = {3, 9, 25, 33, 41, 50}
ZONE_BY_RANGES = (
    (range(1, 4), "este"),
    (range(4, 6), "norte"),
    (range(6, 12), "oeste"),
    (range(12, 14), "sur"),
    (range(14, 17), "este"),
    (range(17, 22), "sur"),
    (range(22, 26), "norte"),
    (range(26, 31), "sur"),
    (range(31, 35), "norte"),
    (range(35, 40), "sur"),
    (range(40, 44), "norte"),
    (range(44, 49), "sur"),
    (range(49, 53), "norte"),
)
LOCATION_LABELS = (
    "Lateral Este · Sector Norte (Fila 1)",
    "Lateral Este · Sector Norte (Fila 2)",
    "Lateral Este · Sector Norte (Fila 3)",
    "Acceso Norte · Zona Preferencial",
    "Acceso Norte · Zona Preferencial",
    "Lateral Oeste · Sector Norte (Fila 1)",
    "Lateral Oeste · Sector Norte (Fila 2)",
    "Lateral Oeste · Sector Norte (Fila 3)",
    "Lateral Oeste · Sector Sur (Fila 1)",
    "Lateral Oeste · Sector Sur (Fila 2)",
    "Lateral Oeste · Sector Sur (Fila 3)",
    "Acceso Sur Principal · Ala Oeste",
    "Acceso Sur Principal · Ala Este",
    "Lateral Este · Sector Sur (Fila 3)",
    "Lateral Este · Sector Sur (Fila 2)",
    "Lateral Este · Sector Sur (Fila 1)",
    "Pabellón Central Sur · Col. Este (Fila 1)",
    "Pabellón Central Sur · Col. Este (Fila 2)",
    "Pabellón Central Sur · Col. Este (Fila 3)",
    "Pabellón Central Sur · Col. Este (Fila 4)",
    "Pabellón Central Sur · Col. Este (Fila 5)",
    "Pabellón Central Norte · Col. Este (Fila 1)",
    "Pabellón Central Norte · Col. Este (Fila 2)",
    "Pabellón Central Norte · Col. Este (Fila 3)",
    "Pabellón Central Norte · Col. Este (Fila 4)",
    "Pabellón Central Sur · Columna 2 (Fila 1)",
    "Pabellón Central Sur · Columna 2 (Fila 2)",
    "Pabellón Central Sur · Columna 2 (Fila 3)",
    "Pabellón Central Sur · Columna 2 (Fila 4)",
    "Pabellón Central Sur · Columna 2 (Fila 5)",
    "Pabellón Central Norte · Columna 2 (Fila 1)",
    "Pabellón Central Norte · Columna 2 (Fila 2)",
    "Pabellón Central Norte · Columna 2 (Fila 3)",
    "Pabellón Central Norte · Columna 2 (Fila 4)",
    "Pabellón Central Sur · Columna 3 (Fila 1)",
    "Pabellón Central Sur · Columna 3 (Fila 2)",
    "Pabellón Central Sur · Columna 3 (Fila 3)",
    "Pabellón Central Sur · Columna 3 (Fila 4)",
    "Pabellón Central Sur · Columna 3 (Fila 5)",
    "Pabellón Central Norte · Columna 3 (Fila 1)",
    "Pabellón Central Norte · Columna 3 (Fila 2)",
    "Pabellón Central Norte · Columna 3 (Fila 3)",
    "Pabellón Central Norte · Columna 3 (Fila 4)",
    "Pabellón Central Sur · Col. Oeste (Fila 1)",
    "Pabellón Central Sur · Col. Oeste (Fila 2)",
    "Pabellón Central Sur · Col. Oeste (Fila 3)",
    "Pabellón Central Sur · Col. Oeste (Fila 4)",
    "Pabellón Central Sur · Col. Oeste (Fila 5)",
    "Pabellón Central Norte · Col. Oeste (Fila 1)",
    "Pabellón Central Norte · Col. Oeste (Fila 2)",
    "Pabellón Central Norte · Col. Oeste (Fila 3)",
    "Pabellón Central Norte · Col. Oeste (Fila 4)",
)
BASIC_BENEFITS = [
    "Estructura modular de aluminio perfil estándar",
    "Panel de fondo y laterales blancos",
    "Cenefa con nombre de la empresa",
    "Iluminación spot LED orientable",
    "1 punto de toma eléctrica monofásica",
    "Acreditaciones para personal expositor",
    "Inclusión en catálogo y directorio web",
]
PACKAGES = (
    {
        "name": "Oro",
        "price": Decimal("1850"),
        "currency": "$us",
        "description": "Para empresas que buscan una presencia destacada en pabellón.",
        "benefits": [
            "Stand de 9 m² en ubicación preferencial",
            "Logo en material gráfico y redes oficiales",
            "Menciones durante el evento",
            "3 credenciales para expositores",
        ],
    },
    {
        "name": "Platino",
        "price": Decimal("2500"),
        "currency": "$us",
        "description": "Máxima visibilidad y ubicación estratégica en accesos principales.",
        "benefits": [
            "Stand individual de 9 m² en esquina o acceso norte",
            "Logo destacado en pórtico principal",
            "Entrevista y cobertura en medios aliados",
            "6 credenciales y pases VIP para clientes",
            "Espacio en el ciclo de conferencias",
        ],
    },
    {
        "name": "Diamante",
        "price": Decimal("3800"),
        "currency": "$us",
        "description": "Copatrocinio oficial con presencia en todas las plataformas y sedes.",
        "benefits": [
            "Stand individual de 9 m² en ubicación central",
            "Participación en la Rueda de Negocios VIP",
            "10 credenciales y pases ilimitados",
            "Presencia en las ediciones de Santa Cruz y Miami",
        ],
    },
)
LOCAL_USERS = (
    ("admin123@emc.com", "Administrador EMC", "admin"),
    ("ejecutivo1@local.test", "Ejecutivo local 1", "ejecutivo"),
    ("ejecutivo2@local.test", "Ejecutivo local 2", "ejecutivo"),
    ("ejecutivo3@local.test", "Ejecutivo local 3", "ejecutivo"),
    ("ejecutivo4@local.test", "Ejecutivo local 4", "ejecutivo"),
)


def stand_zone(slot: int) -> str:
    return next(zone for slots, zone in ZONE_BY_RANGES if slot in slots)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sembrar catálogo y cuentas ficticias para pruebas locales")
    parser.add_argument("--catalog-only", action="store_true", help="No crear usuarios de prueba")
    return parser.parse_args()


async def seed_catalog() -> tuple[int, int]:
    async with get_sessionmaker()() as db:
        zones = {
            zone.name: zone
            for zone in (await db.execute(select(Zone))).scalars().all()
        }
        for name in ("este", "oeste", "norte", "sur"):
            zones.setdefault(name, Zone(name=name))
            db.add(zones[name])
        await db.flush()

        inserted_stands = 0
        for slot in range(1, STAND_COUNT + 1):
            code = f"{slot:02d}"
            existing = await db.scalar(select(Stand).where(Stand.code == code))
            if existing is not None:
                if existing.location_label is None:
                    existing.location_label = LOCATION_LABELS[slot - 1]
                continue
            status = "reservado" if slot in RESERVED_SLOTS else "disponible"
            stand = Stand(
                code=code,
                zone_id=zones[stand_zone(slot)].id,
                type="exterior" if slot <= 16 else "interior",
                area_m2=Decimal("9"),
                price_per_m2=Decimal("98"),
                currency="$us",
                status=status,
                enabled=True,
                map_ref=f"slot-{slot}",
                location_label=LOCATION_LABELS[slot - 1],
                updated_at=datetime.now(UTC),
            )
            db.add(stand)
            await db.flush()
            if status == "reservado":
                db.add(StandEvent(
                    stand_id=stand.id,
                    from_status=None,
                    to_status=status,
                    actor_kind="sistema",
                    actor_id=None,
                    lead_id=None,
                    reason="semilla_plano_oficial",
                    created_at=datetime.now(UTC),
                ))
                record_system(
                    db,
                    action="stand_reservado",
                    entity="stand",
                    entity_id=stand.id,
                    diff={"from": None, "to": status, "reason": "semilla_plano_oficial"},
                )
            inserted_stands += 1

        inserted_packages = 0
        for position, item in enumerate(PACKAGES, start=1):
            existing = await db.scalar(select(Package).where(Package.name == item["name"]))
            if existing is not None:
                continue
            db.add(Package(
                **item,
                applies_to="ambos",
                active=True,
                sort_order=position,
            ))
            inserted_packages += 1

        setting = await db.get(OrganizationSettings, "stand.basic_benefits")
        if setting is None:
            db.add(OrganizationSettings(key="stand.basic_benefits", value=BASIC_BENEFITS))
        existing_rubros = {
            rubro.name
            for rubro in (await db.execute(select(Rubro))).scalars().all()
        }
        for priority, name in enumerate(LOCAL_RUBROS):
            if name not in existing_rubros:
                db.add(Rubro(name=name, priority=priority, active=True))
        await db.commit()
        return inserted_stands, inserted_packages


async def seed_users(password: str, admin_password: str) -> list[str]:
    created: list[str] = []
    async with get_sessionmaker()() as db:
        for email, name, role in LOCAL_USERS:
            existing = await db.scalar(select(User).where(User.email == email))
            if existing is not None:
                if existing.role != role:
                    raise SystemExit(f"La cuenta {email} existe con un rol distinto; se detiene la semilla.")
                continue
            if role == "admin":
                legacy = await db.scalar(select(User).where(User.email == "admin@local.test"))
                if legacy is not None:
                    if legacy.role != role:
                        raise SystemExit(
                            "La cuenta admin@local.test existe con un rol distinto; se detiene la semilla."
                        )
                    legacy.email = email
                    legacy.full_name = name
                    legacy.password_hash = hash_password(admin_password)
                    legacy.failed_logins = 0
                    legacy.locked_until = None
                    created.append(email)
                    continue
            user = await create_user(
                db,
                email=email,
                full_name=name,
                role=role,
                actor_user_id=None,
                password=admin_password if role == "admin" else password,
                display_name=name if role == "ejecutivo" else None,
                accepts_assignments=True,
            )
            if role == "ejecutivo":
                profile = await db.get(ExecutiveProfile, user.id)
                if profile is not None:
                    profile.whatsapp_e164 = None
            created.append(email)
        await db.commit()
    return created


async def seed_local_sender_account() -> bool:
    """Habilita el envío de desarrollo hacia Mailpit, nunca hacia SMTP externo."""
    async with get_sessionmaker()() as db:
        existing = await db.scalar(select(SenderAccount).order_by(SenderAccount.id).limit(1))
        if existing is not None:
            return False
        db.add(SenderAccount(
            email="emc@local.test",
            status="activa",
            daily_cap=200,
            n8n_credential="EMC SMTP",
        ))
        await db.commit()
        return True


async def main() -> None:
    if os.environ.get("EMC_ALLOW_LOCAL_SEED") != "1":
        raise SystemExit("Operación detenida: define EMC_ALLOW_LOCAL_SEED=1 solo para desarrollo local.")
    host = urlsplit(get_settings().database_url).hostname
    if host not in {"localhost", "127.0.0.1", "::1", "db"}:
        raise SystemExit("Operación detenida: el host de base de datos no parece local.")

    args = parse_args()
    new_users: list[str] = []
    if not args.catalog_only:
        password = os.environ.get("LOCAL_SEED_PASSWORD", "")
        admin_password = os.environ.get("LOCAL_ADMIN_PASSWORD", "")
        if not password:
            password = getpass.getpass("Contraseña inicial común de los ejecutivos locales: ")
            confirmation = getpass.getpass("Repite la contraseña: ")
            if password != confirmation:
                raise SystemExit("Las contraseñas no coinciden.")
        if not 8 <= len(password) <= 128:
            raise SystemExit("La contraseña inicial debe tener entre 8 y 128 caracteres.")
        if not admin_password:
            admin_password = password
        if not 8 <= len(admin_password) <= 128:
            raise SystemExit("La contraseña inicial del administrador debe tener entre 8 y 128 caracteres.")

    stands, packages = await seed_catalog()
    if not args.catalog_only:
        new_users = await seed_users(password, admin_password)
        sender_created = await seed_local_sender_account()
    print(f"Catálogo local: {stands} stands y {packages} paquetes nuevos.")
    if new_users:
        print("Cuentas locales creadas (contraseña inicial común para los ejecutivos):")
        for email in new_users:
            print(f"  {email}")
    if not args.catalog_only and sender_created:
        print("Cuenta local de envío habilitada para Mailpit.")


if __name__ == "__main__":
    asyncio.run(main())
