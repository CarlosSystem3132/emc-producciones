"""Modelo ORM del módulo `imports`: carga de empresas desde CSV (`docs/03` §3.2).

Estados y columnas según `docs/04` §1.3 y §4.1:

- `imports` registra el archivo, su autor, el resumen de la validación, el modo
  de asignación (carga administrativa) y la revisión administrativa.
- `import_rows` conserva cada fila original, su resultado individual, la decisión
  administrativa y el motivo de rechazo.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

# Estados de la importación (`docs/04` §1.3).
STATUS_PROCESANDO = "procesando"
STATUS_PENDIENTE_APROBACION = "pendiente_aprobacion"
STATUS_APROBADA = "aprobada"
STATUS_RECHAZADA = "rechazada"
STATUS_PARCIAL = "parcial"
IMPORT_STATUSES = (
    STATUS_PROCESANDO,
    STATUS_PENDIENTE_APROBACION,
    STATUS_APROBADA,
    STATUS_RECHAZADA,
    STATUS_PARCIAL,
)

# Resultado individual de la fila (`docs/04` §1.3). `pendiente` espera decisión;
# `duplicada` y `error` nacen en la validación y se resuelven con la revisión.
ROW_PENDIENTE = "pendiente"
ROW_APROBADA = "aprobada"
ROW_RECHAZADA = "rechazada"
ROW_DUPLICADA = "duplicada"
ROW_ERROR = "error"
ROW_RESULTS = (
    ROW_PENDIENTE,
    ROW_APROBADA,
    ROW_RECHAZADA,
    ROW_DUPLICADA,
    ROW_ERROR,
)

# Modo de asignación de la carga administrativa (`docs/04` §4.1).
MODE_EQUITATIVA = "equitativa"
MODE_EJECUTIVO_ESPECIFICO = "ejecutivo_especifico"
MODE_SIN_ASIGNAR = "sin_asignar"
ASSIGNMENT_MODES = (MODE_EQUITATIVA, MODE_EJECUTIVO_ESPECIFICO, MODE_SIN_ASIGNAR)


class Import(Base):
    __tablename__ = "imports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('procesando', 'pendiente_aprobacion', 'aprobada', 'rechazada', 'parcial')",
            name="status",
        ),
        CheckConstraint(
            "assignment_mode IS NULL OR assignment_mode IN "
            "('equitativa', 'ejecutivo_especifico', 'sin_asignar')",
            name="assignment_mode",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: Autor de la carga.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Ejecutivo que presenta el archivo a aprobación (`docs/04` §4.1).
    submitted_by_exec_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    filename: Mapped[str | None] = mapped_column(String(200))
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ok: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=STATUS_PROCESANDO)
    #: Solo carga administrativa (`docs/04` §4.1).
    assignment_mode: Mapped[str | None] = mapped_column(String(30))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Fecha de la carga, que muestra la bandeja de aprobación (`docs/03` §3.2.1).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint(
            "result IN ('pendiente', 'aprobada', 'rechazada', 'duplicada', 'error')",
            name="result",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    detail: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(300))
