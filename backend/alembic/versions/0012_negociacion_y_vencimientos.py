"""Negociación y vencimientos de la reserva (docs/04 §1.3, §4.2 y §7.5).

- Estados de reserva documentados: `bloqueo_temporal`, `en_negociacion`,
  `reservado`, `vendido`, `expirada`, `cancelada`. El valor legado `cancelado`
  se corrige a `cancelada` (concordancia de los documentos).
- Plazos excluyentes: `initial_hold_expires_at` (bloqueo web) y
  `negotiation_expires_at` (negociación), más `negotiation_started_at`,
  `expired_at` y `cancelled_at`.
- Tabla `reservation_extensions` para la extensión administrativa del plazo
  (`docs/12` DEC-08).
- El índice único parcial de reservas activas cubre los cuatro estados activos:
  `expirada` y `cancelada` no lo ocupan (`docs/04` §4.2).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE = "('bloqueo_temporal', 'en_negociacion', 'reservado', 'vendido')"
ALL_STATUSES = (
    "('bloqueo_temporal', 'en_negociacion', 'reservado', 'vendido', 'expirada', 'cancelada')"
)


def upgrade() -> None:
    # 1) Plazos y marcas de cierre (`docs/04` §1.3).
    op.add_column(
        "reservations", sa.Column("initial_hold_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "reservations", sa.Column("negotiation_started_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "reservations", sa.Column("negotiation_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "reservations", sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "reservations", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True)
    )

    # 2) Estados: el valor legado `cancelado` pasa a `cancelada`.
    op.execute("UPDATE reservations SET status = 'cancelada' WHERE status = 'cancelado'")
    # SQL directo para no pasar por la convención de nombres de `Base.metadata`,
    # que reescribiría `ck_reservations_status` como `ck_reservations_<nombre>`.
    op.execute("ALTER TABLE reservations DROP CONSTRAINT ck_reservations_status")
    op.execute(
        f"ALTER TABLE reservations ADD CONSTRAINT ck_reservations_status CHECK (status IN {ALL_STATUSES})"
    )

    # 3) Índice único parcial: solo las reservas activas ocupan el stand.
    op.drop_index("uq_reservations_stand_activa", table_name="reservations")
    op.create_index(
        "uq_reservations_stand_activa",
        "reservations",
        ["stand_id"],
        unique=True,
        postgresql_where=sa.text(f"status IN {ACTIVE}"),
    )

    # 4) Extensiones del plazo de negociación (`docs/04` §4.2).
    op.create_table(
        "reservation_extensions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "reservation_id",
            sa.Integer(),
            sa.ForeignKey("reservations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("old_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("new_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_reservation_extensions_reservation_id",
        "reservation_extensions",
        ["reservation_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reservation_extensions_reservation_id", table_name="reservation_extensions"
    )
    op.drop_table("reservation_extensions")

    op.drop_index("uq_reservations_stand_activa", table_name="reservations")
    op.create_index(
        "uq_reservations_stand_activa",
        "reservations",
        ["stand_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('reservado', 'vendido')"),
    )
    op.execute("ALTER TABLE reservations DROP CONSTRAINT ck_reservations_status")
    op.execute(
        "ALTER TABLE reservations ADD CONSTRAINT ck_reservations_status "
        "CHECK (status IN ('reservado', 'vendido', 'cancelada'))"
    )
    op.execute("UPDATE reservations SET status = 'cancelado' WHERE status = 'cancelada'")

    op.drop_column("reservations", "cancelled_at")
    op.drop_column("reservations", "expired_at")
    op.drop_column("reservations", "negotiation_expires_at")
    op.drop_column("reservations", "negotiation_started_at")
    op.drop_column("reservations", "initial_hold_expires_at")
