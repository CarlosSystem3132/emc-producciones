"""Importación de empresas (`docs/05` §2.2, `docs/06` AF-08).

Flujo documentado:

1. `preview_import` valida, normaliza y detecta duplicados contra la base y
   dentro del archivo. Ninguna fila crea empresa todavía (`docs/04` §4.1).
2. El administrador confirma su carga (`confirm_import`) o revisa las filas que
   presentó un ejecutivo (`review_rows`, `docs/12` DEC-05).
3. Solo las filas **nuevas** crean empresa y encolan la invitación inicial
   (`docs/12` §4). Una fila duplicada conserva la empresa existente y su
   propietario y nunca dispara invitación (EMC-004); si su duplicado no llegó a
   materializar una empresa (por ejemplo, la fila par fue rechazada), la fila se
   trata como nueva y nada se pierde.

La importación es exclusivamente CSV contra la plantilla fija (`docs/01` §3
excluye Excel) y los duplicados nunca se fusionan automáticamente (`docs/04` §4).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import ProblemError
from app.modules.assignment.service import choose_executive
from app.modules.audit import service as audit_service
from app.modules.companies.models import Company, Rubro
from app.modules.companies.repository import create_company, normalize_name
from app.modules.duplicates.service import find_duplicate_signals
from app.modules.imports.models import (
    MODE_EJECUTIVO_ESPECIFICO,
    MODE_EQUITATIVA,
    MODE_SIN_ASIGNAR,
    ROW_APROBADA,
    ROW_DUPLICADA,
    ROW_ERROR,
    ROW_PENDIENTE,
    ROW_RECHAZADA,
    STATUS_APROBADA,
    STATUS_PARCIAL,
    STATUS_PENDIENTE_APROBACION,
    STATUS_PROCESANDO,
    STATUS_RECHAZADA,
    Import,
    ImportRow,
)
from app.modules.outbound.invitations import MOTIVO_SIN_PLANTILLA, invite_company
from app.modules.users.models import ROLE_ADMIN, User

#: Tamaño máximo de la carga (`docs/03` §3.2): 5 MB.
MAX_IMPORT_BYTES = 5 * 1024 * 1024

# Columnas de la plantilla de importación (`docs/03` §3.2): empresa, rubro,
# nombre del contacto, cargo, correo, WhatsApp, teléfono, ciudad y país.
TEMPLATE_COLUMNS = (
    "legal_name",
    "rubro",
    "contact_name",
    "contact_position",
    "contact_email",
    "contact_whatsapp",
    "contact_phone",
    "city",
    "country",
)


def template_csv() -> str:
    return ",".join(TEMPLATE_COLUMNS) + "\n"


def parse_upload(filename: str, data: bytes) -> tuple[list[str], list[list[str]]]:
    """Lee un `.csv` y devuelve encabezados y filas (`docs/03` §3.2).

    La carga es **solo CSV contra la plantilla fija** (`docs/01` §3 excluye la
    importación de Excel). El mapeo de columnas lo hace el panel con estos
    encabezados; aquí solo se extrae la tabla.
    """
    if len(data) > MAX_IMPORT_BYTES:
        raise ProblemError(422, "file_too_large")
    if not data:
        raise ProblemError(422, "unsupported_file")
    if (filename or "").lower().endswith(".csv"):
        return _parse_csv(data)
    raise ProblemError(422, "unsupported_file")


def _parse_csv(data: bytes) -> tuple[list[str], list[list[str]]]:
    import csv
    import io

    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    table = [[cell.strip() for cell in row] for row in reader if any(cell.strip() for cell in row)]
    return _split_header(table)


def _split_header(table: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    if not table:
        raise ProblemError(422, "validation_error", reason="empty_import_file")
    headers = table[0]
    rows = [row + [""] * (len(headers) - len(row)) for row in table[1:]]
    return headers, rows


# ---------------------------------------------------------------------------
# Vista previa y presentación
# ---------------------------------------------------------------------------


async def preview_import(
    db: AsyncSession,
    *,
    user_id: int | None,
    filename: str | None,
    rows: list[dict[str, Any]],
) -> Import:
    """Previsualiza la carga y clasifica cada fila (`docs/06` AF-08 pasos 1-2).

    - `pendiente`: fila válida, espera la confirmación o la revisión.
    - `duplicada`: posible duplicado contra la base o dentro del archivo.
    - `error`: faltan campos obligatorios.

    No se crea ninguna empresa ni se envía correo en este paso.
    """
    import_row = Import(
        user_id=user_id, filename=filename, total=len(rows), status=STATUS_PROCESANDO
    )
    db.add(import_row)
    await db.flush()

    seen_names: dict[str, int] = {}
    ok = duplicates = errors = 0

    for index, raw in enumerate(rows, start=1):
        legal_name = (raw.get("legal_name") or "").strip()
        country = (raw.get("country") or "").strip()
        result: str = ROW_PENDIENTE
        detail: dict[str, Any] | None = None
        if not legal_name or not country:
            result = ROW_ERROR
            detail = {"reason": "missing_required_fields"}
            errors += 1
        else:
            normalized = normalize_name(legal_name)
            emails = [raw.get("contact_email") or ""]
            phones = [raw.get("contact_whatsapp") or "", raw.get("contact_phone") or ""]
            matches = await find_duplicate_signals(
                db,
                legal_name=legal_name,
                normalized_name=normalized,
                tax_id=raw.get("tax_id"),
                emails=emails,
                phones=phones,
            )
            # Duplicado dentro del mismo archivo por razón social normalizada.
            if normalized in seen_names:
                matches = [*matches, (0, None, {"in_file_row": seen_names[normalized]})]
            else:
                seen_names[normalized] = index

            if matches:
                result = ROW_DUPLICADA
                detail = {
                    "matches": [
                        {**m[2]} if m[0] == 0 else {"company_id": m[0], "score": str(m[1]), **m[2]}
                        for m in matches
                    ]
                }
                duplicates += 1
            else:
                result, detail = ROW_PENDIENTE, None
                ok += 1

        db.add(
            ImportRow(import_id=import_row.id, row_number=index, raw=raw, result=result, detail=detail)
        )

    import_row.ok = ok
    import_row.duplicates = duplicates
    import_row.errors = errors
    await db.commit()
    await db.refresh(import_row)
    return import_row


async def submit_import(
    db: AsyncSession,
    import_row: Import,
    *,
    actor_user_id: int,
) -> Import:
    """Presenta la carga del ejecutivo a aprobación (`docs/04` §6.4).

    Pasa a `pendiente_aprobacion` y registra al ejecutivo remitente. No se crea
    ninguna empresa ni se envía correo hasta la aprobación (`docs/12` DEC-05).
    La operación es idempotente: volver a presentar una importación ya enviada
    no cambia el resultado.
    """
    if import_row.status not in (STATUS_PROCESANDO, STATUS_PENDIENTE_APROBACION):
        raise ProblemError(409, "already_processed", status=import_row.status)
    import_row.status = STATUS_PENDIENTE_APROBACION
    import_row.submitted_by_exec_id = actor_user_id
    audit_service.record(
        db, action="importacion_enviada", entity="import", entity_id=import_row.id,
        actor_user_id=actor_user_id,
        diff={"filas": import_row.total, "status": import_row.status},
    )
    await db.commit()
    await db.refresh(import_row)
    return import_row


# ---------------------------------------------------------------------------
# Confirmación administrativa y revisión por fila
# ---------------------------------------------------------------------------


async def confirm_import(
    db: AsyncSession,
    import_row: Import,
    *,
    actor_user_id: int,
    assignment_mode: str,
    owner_executive_id: int | None = None,
) -> dict[str, Any]:
    """Confirma una carga del administrador (`docs/12` §4, `docs/04` §4.1).

    - `equitativa`: reparto por menor cartera activa, fila a fila.
    - `ejecutivo_especifico`: todas las empresas al ejecutivo indicado.
    - `sin_asignar`: sin propietario.

    Solo las filas nuevas crean empresa; las duplicadas conservan la empresa
    existente y su propietario (EMC-004).

    La confirmación es exclusiva de las cargas del administrador (`docs/04`
    §6.3): la cartera de un ejecutivo solo se incorpora por aprobación de filas
    (`docs/12` DEC-05).
    """
    await _require_admin_load(db, import_row)
    if import_row.status != STATUS_PROCESANDO:
        raise ProblemError(409, "already_processed", status=import_row.status)
    _validate_mode(assignment_mode, owner_executive_id)
    import_row.assignment_mode = assignment_mode

    outcome = Outcome()
    for row in await _rows_of(db, import_row):
        owner = await _resolve_owner(
            db, assignment_mode=assignment_mode, owner_executive_id=owner_executive_id
        )
        await _apply(
            db, import_row=import_row, row=row, owner=owner,
            actor_user_id=actor_user_id, origin="carga_admin", outcome=outcome,
        )

    await _finalize(db, import_row, actor_user_id=actor_user_id, outcome=outcome)
    return outcome.summary()


async def review_rows(
    db: AsyncSession,
    import_row: Import,
    *,
    actor_user_id: int,
    decisions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Revisión administrativa de las filas que presentó un ejecutivo
    (`docs/03` §3.2.1, `docs/12` DEC-05).

    Cada fila se aprueba o se rechaza, individualmente o en lote. Aprobar una
    fila nueva la crea en la cartera del ejecutivo remitente y encola la
    invitación inicial si es elegible; una fila duplicada conserva la empresa
    existente y su propietario. Rechazar conserva la fila y el motivo.
    """
    if import_row.status != STATUS_PENDIENTE_APROBACION:
        raise ProblemError(409, "not_pending_approval", status=import_row.status)
    if not decisions:
        raise ProblemError(422, "validation_error", reason="empty_decision")

    rows_by_id = {row.id: row for row in await _rows_of(db, import_row)}
    owner = import_row.submitted_by_exec_id or import_row.user_id
    outcome = Outcome()

    for decision in decisions:
        row = rows_by_id.get(int(decision.get("row_id") or 0))
        if row is None:
            raise ProblemError(404, "not_found", entity="import_row")
        if row.result not in (ROW_PENDIENTE, ROW_DUPLICADA):
            raise ProblemError(409, "row_not_reviewable", row_id=row.id, result=row.result)
        if decision.get("action") == "rechazar":
            row.result = ROW_RECHAZADA
            row.rejection_reason = str(decision.get("reason") or "").strip()[:300] or None
            outcome.rechazadas += 1
            outcome.filas.append({"row_id": row.id, "result": row.result, "outcome": "rechazada"})
            continue
        await _apply(
            db, import_row=import_row, row=row, owner=owner,
            actor_user_id=actor_user_id, origin="carga_ejecutivo", outcome=outcome,
        )

    await _finalize(db, import_row, actor_user_id=actor_user_id, outcome=outcome)
    return outcome.summary()


class Outcome:
    """Acumula el resultado de una confirmación o de una revisión."""

    def __init__(self) -> None:
        self.creadas: list[int] = []
        self.conservadas: list[int] = []
        self.rechazadas = 0
        self.invitadas = 0
        self.omitidas: list[dict[str, Any]] = []
        self.filas: list[dict[str, Any]] = []

    def summary(self) -> dict[str, Any]:
        return {
            "created": len(self.creadas),
            "company_ids": self.creadas,
            "conservadas": self.conservadas,
            "rechazadas": self.rechazadas,
            "invitadas": self.invitadas,
            "omitidas": self.omitidas,
            "rows": self.filas,
        }


async def _rows_of(db: AsyncSession, import_row: Import) -> list[ImportRow]:
    return list(
        (
            await db.execute(
                select(ImportRow)
                .where(ImportRow.import_id == import_row.id)
                .order_by(ImportRow.row_number)
            )
        ).scalars()
    )


async def _require_admin_load(db: AsyncSession, import_row: Import) -> None:
    """Solo las cargas del administrador admiten confirmación directa.

    Una importación de ejecutivo se procesa únicamente con la revisión de filas
    (`review_rows`), de modo que sus empresas siempre queden en su cartera
    (`docs/04` §4.1 y §6.3).
    """
    if import_row.submitted_by_exec_id is not None:
        raise ProblemError(409, "not_admin_import", status=import_row.status)
    if import_row.user_id is not None:
        author = await db.get(User, import_row.user_id)
        if author is not None and author.role != ROLE_ADMIN:
            raise ProblemError(409, "not_admin_import", status=import_row.status)


def _validate_mode(assignment_mode: str, owner_executive_id: int | None) -> None:
    if assignment_mode not in (MODE_EQUITATIVA, MODE_EJECUTIVO_ESPECIFICO, MODE_SIN_ASIGNAR):
        raise ProblemError(422, "validation_error", reason="unknown_assignment_mode")
    if assignment_mode == MODE_EJECUTIVO_ESPECIFICO and owner_executive_id is None:
        raise ProblemError(422, "validation_error", reason="owner_executive_required")


async def _resolve_owner(
    db: AsyncSession, *, assignment_mode: str, owner_executive_id: int | None
) -> int | None:
    """Propietario de la fila según el modo elegido por el administrador."""
    if assignment_mode == MODE_EJECUTIVO_ESPECIFICO:
        return owner_executive_id
    if assignment_mode == MODE_SIN_ASIGNAR:
        return None
    return await choose_executive(db)


async def _apply(
    db: AsyncSession,
    *,
    import_row: Import,
    row: ImportRow,
    owner: int | None,
    actor_user_id: int | None,
    origin: str,
    outcome: Outcome,
) -> None:
    """Aplica la aprobación de una fila.

    Fila nueva: crea la empresa y encola la invitación inicial si es elegible.
    Fila duplicada: conserva la empresa existente y su propietario; no crea una
    segunda empresa ni envía invitación (EMC-004).
    """
    now = utc_now()
    kept: int | None = None
    if row.result == ROW_DUPLICADA:
        kept = await _keep_existing(db, row=row, owner=owner, actor_user_id=actor_user_id)

    if kept is not None:
        row.result = ROW_APROBADA
        row.approved_at = now
        row.detail = {**_detail_dict(row), "outcome": "conservada", "company_id": kept}
        outcome.conservadas.append(kept)
        outcome.filas.append(
            {"row_id": row.id, "result": row.result, "company_id": kept, "outcome": "conservada"}
        )
        return

    # Fila nueva (o duplicada cuyo par no llegó a crear empresa).
    company = await create_company(
        db,
        legal_name=row.raw["legal_name"],
        country=row.raw["country"],
        origin=origin,
        created_by=actor_user_id,
        owner_executive_id=owner,
        rubro_id=row.raw.get("rubro_id") or await _resolve_rubro_id(db, row.raw.get("rubro")),
        department=row.raw.get("department"),
        city=row.raw.get("city"),
        tax_id=row.raw.get("tax_id"),
        website=row.raw.get("website"),
        contact=_row_contact(row.raw),
    )
    if not _reachable(row.raw):
        # Sin correo, WhatsApp ni teléfono la empresa queda «sin contacto»,
        # aunque conserve un contacto con solo nombre (`docs/03` §3.2).
        company.contact_status = "sin_contacto"
    row.result = ROW_APROBADA
    row.approved_at = now
    row.detail = {**_detail_dict(row), "outcome": "creada", "company_id": company.id}
    outcome.creadas.append(company.id)
    outcome.filas.append(
        {"row_id": row.id, "result": row.result, "company_id": company.id, "outcome": "creada"}
    )

    motivo = await _queue_initial_invitation(db, company=company, outcome=outcome)
    if motivo is not None:
        row.detail = {**_detail_dict(row), "invitacion": motivo}


def _detail_dict(row: ImportRow) -> dict[str, Any]:
    """Detalle de la fila como diccionario (acepta el formato legado en lista)."""
    detail = row.detail
    return dict(detail) if isinstance(detail, dict) else {}


def _reachable(raw: dict[str, Any]) -> bool:
    """La fila trae algún canal de contacto (correo, WhatsApp o teléfono)."""
    return bool(raw.get("contact_email") or raw.get("contact_whatsapp") or raw.get("contact_phone"))


def _row_contact(raw: dict[str, Any]) -> dict[str, Any] | None:
    if not (raw.get("contact_email") or raw.get("contact_whatsapp") or raw.get("contact_name")):
        return None
    return {
        "full_name": raw.get("contact_name"),
        "position": raw.get("contact_position"),
        "email": raw.get("contact_email"),
        "whatsapp_e164": raw.get("contact_whatsapp"),
        "phone": raw.get("contact_phone"),
    }


async def _keep_existing(
    db: AsyncSession, *, row: ImportRow, owner: int | None, actor_user_id: int | None
) -> int | None:
    """Empresa existente que provoca el duplicado, si ya está materializada.

    Conserva su propietario; solo una empresa **sin** propietario recibe el que
    corresponde a la importación (`docs/01` §5.1).
    """
    company_id = await _existing_company_id(db, row)
    if company_id is None:
        return None
    company = await db.get(Company, company_id)
    if company is None:
        return None
    if company.owner_executive_id is None and owner is not None:
        company.owner_executive_id = owner
        audit_service.record(
            db, action="empresa_asignada", entity="company", entity_id=company.id,
            actor_user_id=actor_user_id, diff={"from": None, "to": owner, "reason": "importacion"},
        )
    return company.id


async def _existing_company_id(db: AsyncSession, row: ImportRow) -> int | None:
    """Empresa ya existente que provoca el duplicado (base o misma importación)."""
    matches = (row.detail or {}).get("matches") if isinstance(row.detail, dict) else None
    for match in matches or []:
        company_id = match.get("company_id")
        if company_id:
            return int(company_id)
        in_file_row = match.get("in_file_row")
        if not in_file_row:
            continue
        sibling = (
            await db.execute(
                select(ImportRow).where(
                    ImportRow.import_id == row.import_id,
                    ImportRow.row_number == int(in_file_row),
                )
            )
        ).scalar_one_or_none()
        detail = sibling.detail if sibling is not None and isinstance(sibling.detail, dict) else None
        created = (detail or {}).get("company_id")
        if created:
            return int(created)
    return None


async def _queue_initial_invitation(
    db: AsyncSession, *, company: Company, outcome: Outcome
) -> str | None:
    """Encola la invitación inicial de una empresa nueva elegible (AF-04).

    Es texto plano, sin adjuntos (`docs/12` DEC-10). Devuelve el motivo cuando
    no se encola, para que quede en el detalle de la fila.
    """
    from app.modules.outbound import service as outbound_service

    try:
        message, motivo = await invite_company(db, company=company, index=len(outcome.creadas))
    except ProblemError as error:
        if error.code != "template_not_published":
            raise
        outcome.omitidas.append({"company_id": company.id, "motivo": MOTIVO_SIN_PLANTILLA})
        return MOTIVO_SIN_PLANTILLA
    if message is None:
        outcome.omitidas.append({"company_id": company.id, "motivo": motivo})
        return motivo
    outcome.invitadas += 1
    await outbound_service.notify_outbound_ready(db)
    return None


async def _finalize(
    db: AsyncSession, import_row: Import, *, actor_user_id: int | None, outcome: Outcome
) -> None:
    """Cierra la importación con su estado final y audita la decisión."""
    rows = await _rows_of(db, import_row)
    pendientes = [r for r in rows if r.result in (ROW_PENDIENTE, ROW_DUPLICADA)]
    aprobadas = [r for r in rows if r.result == ROW_APROBADA]
    rechazadas = [r for r in rows if r.result == ROW_RECHAZADA]

    if pendientes:
        status = STATUS_PENDIENTE_APROBACION
    elif aprobadas and rechazadas:
        status = STATUS_PARCIAL
    elif aprobadas:
        status = STATUS_APROBADA
    else:
        status = STATUS_RECHAZADA

    import_row.status = status
    import_row.reviewed_by = actor_user_id
    import_row.reviewed_at = utc_now()
    audit_service.record(
        db,
        action="importacion_rechazada" if status == STATUS_RECHAZADA else "importacion_aprobada",
        entity="import",
        entity_id=import_row.id,
        actor_user_id=actor_user_id,
        diff={
            "status": status,
            "creadas": len(outcome.creadas),
            "conservadas": len(outcome.conservadas),
            "rechazadas": outcome.rechazadas,
            "invitadas": outcome.invitadas,
        },
    )
    await db.commit()


async def _resolve_rubro_id(db: AsyncSession, name: Any) -> int | None:
    """Resuelve el rubro por nombre contra el catálogo del administrador
    (`docs/03` §3.12). Un rubro desconocido no se inventa: queda sin asignar."""
    if not name:
        return None
    normalized = normalize_name(str(name))
    rows = (await db.execute(select(Rubro))).scalars()
    for rubro in rows:
        if normalize_name(rubro.name) == normalized:
            return rubro.id
    return None
