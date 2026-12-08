"""Importación de empresas (`docs/05` §2.2): plantilla, normalización, duplicados
y confirmación. Nunca se fusiona automáticamente (`docs/04` §4).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.assignment.service import choose_executive
from app.modules.companies.models import Rubro
from app.modules.companies.repository import create_company, normalize_name
from app.modules.duplicates.service import Match, find_duplicate_signals, register_candidates
from app.modules.imports.models import Import, ImportRow

RESULT_OK = "ok"
RESULT_DUPLICADO = "duplicado"
RESULT_ERROR = "error"

#: Tamaño máximo de la carga (`docs/03` §3.2): 5 MB.
MAX_IMPORT_BYTES = 5 * 1024 * 1024


def parse_upload(filename: str, data: bytes) -> tuple[list[str], list[list[str]]]:
    """Lee un `.csv` o `.xlsx` y devuelve encabezados y filas (`docs/03` §3.2).

    El mapeo de columnas lo hace el panel con estos encabezados; aquí solo se
    extrae la tabla. El `.xlsx` usa `openpyxl` (hoja activa).
    """
    if len(data) > MAX_IMPORT_BYTES:
        raise ProblemError(422, "file_too_large")
    if not data:
        raise ProblemError(422, "unsupported_file")
    lowered = (filename or "").lower()
    if lowered.endswith(".xlsx"):
        return _parse_xlsx(data)
    if lowered.endswith(".csv"):
        return _parse_csv(data)
    raise ProblemError(422, "unsupported_file")


def _parse_csv(data: bytes) -> tuple[list[str], list[list[str]]]:
    import csv
    import io

    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    table = [[cell.strip() for cell in row] for row in reader if any(cell.strip() for cell in row)]
    return _split_header(table)


def _parse_xlsx(data: bytes) -> tuple[list[str], list[list[str]]]:
    import io

    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover - dependencia declarada en requirements
        raise ProblemError(422, "unsupported_file") from exc
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # zip/XML inválido
        raise ProblemError(422, "unsupported_file") from exc
    sheet = workbook.active
    table = [
        ["" if value is None else str(value).strip() for value in row]
        for row in sheet.iter_rows(values_only=True)
    ]
    table = [row for row in table if any(cell for cell in row)]
    return _split_header(table)


def _split_header(table: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    if not table:
        raise ProblemError(422, "validation_error", reason="empty_import_file")
    headers = table[0]
    rows = [row + [""] * (len(headers) - len(row)) for row in table[1:]]
    return headers, rows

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


async def preview_import(
    db: AsyncSession,
    *,
    user_id: int | None,
    filename: str | None,
    rows: list[dict[str, Any]],
    origin: str,
) -> Import:
    """Previsualiza la carga: marca filas ok/duplicado/error y registra candidatos."""
    import_row = Import(
        user_id=user_id, filename=filename, total=len(rows), status="previsualizacion"
    )
    db.add(import_row)
    await db.flush()

    seen_names: dict[str, int] = {}
    ok = duplicates = errors = 0

    for index, raw in enumerate(rows, start=1):
        legal_name = (raw.get("legal_name") or "").strip()
        country = (raw.get("country") or "").strip()
        result: str = RESULT_OK
        detail: dict[str, Any] | None = None
        if not legal_name or not country:
            result = RESULT_ERROR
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
                result = RESULT_DUPLICADO
                detail = {
                    "matches": [
                        {**m[2]} if m[0] == 0 else {"company_id": m[0], "score": str(m[1]), **m[2]}
                        for m in matches
                    ]
                }
                duplicates += 1
            else:
                result, detail = RESULT_OK, None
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


async def confirm_import(
    db: AsyncSession,
    import_row: Import,
    *,
    actor_user_id: int | None,
    is_admin: bool,
    owner_executive_id: int | None = None,
) -> list[int]:
    """Confirma la importación: crea las empresas y sus contactos.

    - Importación del ejecutivo: las empresas quedan en su cartera.
    - Importación del administrador: reparto equitativo (o `owner_executive_id`).
    """
    if import_row.status == "confirmado":
        raise ProblemError(409, "already_processed")

    rows = (
        await db.execute(
            select(ImportRow).where(ImportRow.import_id == import_row.id).order_by(ImportRow.row_number)
        )
    ).scalars()

    created: list[int] = []
    row_companies: dict[int, int] = {}
    for row in rows:
        if row.result == RESULT_ERROR:
            continue
        raw = row.raw
        contact = None
        if raw.get("contact_email") or raw.get("contact_whatsapp") or raw.get("contact_name"):
            contact = {
                "full_name": raw.get("contact_name"),
                "position": raw.get("contact_position"),
                "email": raw.get("contact_email"),
                "whatsapp_e164": raw.get("contact_whatsapp"),
                "phone": raw.get("contact_phone"),
            }

        owner = owner_executive_id
        if owner is None and not is_admin:
            owner = actor_user_id
        if owner is None:
            owner = await choose_executive(db)

        company = await create_company(
            db,
            legal_name=raw["legal_name"],
            country=raw["country"],
            origin="carga_admin" if is_admin else "carga_ejecutivo",
            created_by=actor_user_id,
            owner_executive_id=owner,
            rubro_id=raw.get("rubro_id") or await _resolve_rubro_id(db, raw.get("rubro")),
            department=raw.get("department"),
            city=raw.get("city"),
            tax_id=raw.get("tax_id"),
            website=raw.get("website"),
            contact=contact,
        )
        created.append(company.id)
        row_companies[row.row_number] = company.id

        if row.result == RESULT_DUPLICADO and isinstance(row.detail, dict):
            # Candidatos contra la base (`company_id`) y dentro del mismo archivo
            # (`in_file_row`), según `docs/06` AF-08.
            matches: list[Match] = []
            for m in row.detail.get("matches", []):
                other = m.get("company_id") or row_companies.get(m.get("in_file_row"))
                if other:
                    matches.append((int(other), None, {"signals": [m]}))
            if matches:
                await register_candidates(db, company_a=company.id, matches=matches)

    import_row.status = "confirmado"
    await db.commit()
    return created
