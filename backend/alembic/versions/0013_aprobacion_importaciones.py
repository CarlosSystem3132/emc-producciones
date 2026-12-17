"""Aprobación de importaciones (docs/04 §1.3 y §4.1; docs/12 DEC-05 y DEV-19/21).

- `imports` modela el envío del ejecutivo (`submitted_by_exec_id`), la revisión
  administrativa (`reviewed_by`, `reviewed_at`) y el modo de asignación de la
  carga administrativa (`assignment_mode`).
- `import_rows` modela la decisión por fila (`approved_at`, `rejection_reason`).
- Los estados pasan a los valores documentados: `procesando`,
  `pendiente_aprobacion`, `aprobada`, `rechazada`, `parcial` en la importación y
  `pendiente`, `aprobada`, `rechazada`, `duplicada`, `error` en la fila.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IMPORT_STATUSES = (
    "('procesando', 'pendiente_aprobacion', 'aprobada', 'rechazada', 'parcial')"
)
ROW_RESULTS = "('pendiente', 'aprobada', 'rechazada', 'duplicada', 'error')"
ASSIGNMENT_MODES = "('equitativa', 'ejecutivo_especifico', 'sin_asignar')"


def upgrade() -> None:
    # 1) Columnas de envío, revisión y asignación (`docs/04` §1.3, §4.1).
    op.add_column("imports", sa.Column("submitted_by_exec_id", sa.Integer(), nullable=True))
    op.add_column("imports", sa.Column("assignment_mode", sa.String(length=30), nullable=True))
    op.add_column("imports", sa.Column("reviewed_by", sa.Integer(), nullable=True))
    op.add_column("imports", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        op.f("fk_imports_submitted_by_exec_id_users"), "imports", "users",
        ["submitted_by_exec_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_imports_reviewed_by_users"), "imports", "users",
        ["reviewed_by"], ["id"], ondelete="SET NULL",
    )
    op.add_column("import_rows", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("import_rows", sa.Column("rejection_reason", sa.String(length=300), nullable=True))

    # 2) Valores legados de resultado de fila: `ok` era una fila confirmada cuya
    #    empresa se creó; `duplicado` era el posible duplicado de la validación.
    op.execute("UPDATE import_rows SET result = 'aprobada' WHERE result = 'ok'")
    op.execute("UPDATE import_rows SET result = 'duplicada' WHERE result = 'duplicado'")
    op.execute("UPDATE import_rows SET approved_at = now() WHERE result = 'aprobada'")

    # 3) Valores legados de estado de la importación.
    op.execute("UPDATE imports SET status = 'procesando' WHERE status = 'previsualizacion'")
    op.execute("UPDATE imports SET status = 'aprobada' WHERE status = 'confirmado'")

    # 4) CHECK de los estados documentados. SQL directo para respetar los
    #    nombres de la convención de `Base.metadata` (`ck_<tabla>_<nombre>`).
    op.execute(
        f"ALTER TABLE imports ADD CONSTRAINT ck_imports_status CHECK (status IN {IMPORT_STATUSES})"
    )
    op.execute(
        "ALTER TABLE imports ADD CONSTRAINT ck_imports_assignment_mode CHECK "
        f"(assignment_mode IS NULL OR assignment_mode IN {ASSIGNMENT_MODES})"
    )
    op.execute(
        f"ALTER TABLE import_rows ADD CONSTRAINT ck_import_rows_result CHECK (result IN {ROW_RESULTS})"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE import_rows DROP CONSTRAINT ck_import_rows_result")
    op.execute("ALTER TABLE imports DROP CONSTRAINT ck_imports_assignment_mode")
    op.execute("ALTER TABLE imports DROP CONSTRAINT ck_imports_status")

    op.execute("UPDATE imports SET status = 'confirmado' WHERE status = 'aprobada'")
    op.execute("UPDATE imports SET status = 'previsualizacion' WHERE status <> 'confirmado'")
    op.execute("UPDATE import_rows SET result = 'ok' WHERE result = 'aprobada'")
    op.execute("UPDATE import_rows SET result = 'duplicado' WHERE result = 'duplicada'")

    op.drop_column("import_rows", "rejection_reason")
    op.drop_column("import_rows", "approved_at")
    op.drop_constraint(op.f("fk_imports_reviewed_by_users"), "imports", type_="foreignkey")
    op.drop_constraint(op.f("fk_imports_submitted_by_exec_id_users"), "imports", type_="foreignkey")
    op.drop_column("imports", "reviewed_at")
    op.drop_column("imports", "reviewed_by")
    op.drop_column("imports", "assignment_mode")
    op.drop_column("imports", "submitted_by_exec_id")
