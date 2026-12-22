"""Dimensiones de estado de una empresa (verificación y corrección de estados).

Una empresa tiene **tres dimensiones independientes** que no se mezclan
(`docs/03` §0 y §3.2). Este módulo **deriva** las tres desde sus fuentes únicas,
sin duplicar estado persistido:

- **Informativo** · lista de los tipos de documento alcanzados (invitación,
  constancia, propuesta, contrato, invitación comercial, nutrición). Se enciende
  automáticamente cuando existe ≥1 documento generado o ≥1 envío de ese tipo.
- **Venta** · el proceso comercial: `en_prospeccion`, `reservado`,
  `en_negociacion`, `vendido`, `descartado`. Se deriva del ciclo de vida de la
  reserva/stand (la fuente de verdad de la venta).
- **Seguimiento** · las interacciones/actividades dentro de la negociación
  (línea de tiempo `Activity`): cuántas, cuándo y de qué tipo.

Referencia de reglas: `docs/01` §5 (dimensiones), `docs/04` §1.3 (estados),
`docs/07` (tipos de documento) y `docs/12` (decisiones v1.5).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.documents.models import Document
from app.modules.leads.models import Activity, Lead
from app.modules.outbound.models import OutboundMessage
from app.modules.reservations.models import Reservation

# --- Dimensión Venta -------------------------------------------------------

SALE_EN_PROSPECCION = "en_prospeccion"
SALE_RESERVADO = "reservado"
SALE_EN_NEGOCIACION = "en_negociacion"
SALE_VENDIDO = "vendido"
SALE_DESCARTADO = "descartado"

#: Estados de venta, en orden de avance del proceso comercial.
SALE_STATES: tuple[str, ...] = (
    SALE_EN_PROSPECCION,
    SALE_RESERVADO,
    SALE_EN_NEGOCIACION,
    SALE_VENDIDO,
    SALE_DESCARTADO,
)

#: Estados de venta «abiertos» (no vendido ni descartado).
SALE_OPEN_STATES: tuple[str, ...] = (
    SALE_EN_PROSPECCION,
    SALE_RESERVADO,
    SALE_EN_NEGOCIACION,
)

SALE_STATE_LABELS: dict[str, str] = {
    SALE_EN_PROSPECCION: "En prospección",
    SALE_RESERVADO: "Reservado",
    SALE_EN_NEGOCIACION: "En negociación",
    SALE_VENDIDO: "Vendido",
    SALE_DESCARTADO: "Descartado",
}

# Rango para elegir la oportunidad «más avanzada». `descartado` solo gana cuando
# no queda ninguna oportunidad activa (se maneja aparte).
_SALE_RANK: dict[str, int] = {
    SALE_EN_PROSPECCION: 1,
    SALE_RESERVADO: 2,
    SALE_EN_NEGOCIACION: 3,
    SALE_VENDIDO: 4,
}

# --- Dimensión Informativo -------------------------------------------------

#: Tipos de documento que generan un badge informativo (`docs/07`).
INFORMATIVE_KINDS: tuple[str, ...] = (
    "invitacion",
    "constancia",
    "nutricion",
    "invitacion_comercial",
    "propuesta",
    "contrato",
)

INFORMATIVE_KIND_LABELS: dict[str, str] = {
    "invitacion": "Invitación",
    "constancia": "Constancia",
    "nutricion": "Nutrición",
    "invitacion_comercial": "Invitación comercial",
    "propuesta": "Propuesta",
    "contrato": "Contrato",
}

#: Un envío saliente «cuenta» como documento alcanzado para su tipo. `documento`
#: es el envío de un PDF comercial: se atribuye por el `document_id` asociado.
_OUTBOUND_KIND_TO_INFORMATIVE: dict[str, str] = {
    "invitacion": "invitacion",
    "constancia": "constancia",
    "nutricion": "nutricion",
}


def _lead_sale_state(lead_stage: str, reservation_statuses: list[str]) -> str:
    """Venta de una oportunidad a partir de su etapa y sus reservas.

    La venta la manda el ciclo de vida de la reserva (la fuente de verdad del
    proceso de venta); la etapa del lead aporta los casos sin reserva y el
    descarte explícito (`docs/01` §5.3).
    """
    if lead_stage == SALE_VENDIDO or "vendido" in reservation_statuses:
        return SALE_VENDIDO
    if lead_stage == "negociacion" or "en_negociacion" in reservation_statuses:
        return SALE_EN_NEGOCIACION
    if lead_stage == "reservado" or "reservado" in reservation_statuses:
        return SALE_RESERVADO
    if "bloqueo_temporal" in reservation_statuses:
        # El bloqueo inicial de 30 min es «Reservado» en la dimensión de venta.
        return SALE_RESERVADO
    if lead_stage == "descartado":
        return SALE_DESCARTADO
    return SALE_EN_PROSPECCION


def _company_sale_state(lead_states: list[str]) -> str:
    """Venta de la empresa: la oportunidad más avanzada; `descartado` si todas
    las oportunidades fueron descartadas y no queda ninguna abierta."""
    if not lead_states:
        return SALE_EN_PROSPECCION
    open_states = [s for s in lead_states if s != SALE_DESCARTADO]
    if open_states:
        return max(open_states, key=lambda s: _SALE_RANK.get(s, 0))
    return SALE_DESCARTADO


async def compute_company_states(
    db: AsyncSession, companies: list[Any]
) -> dict[int, dict[str, Any]]:
    """Deriva las tres dimensiones por lotes para una lista de empresas.

    Devuelve `{company_id: {"sale_state", "informative", "seguimiento"}}`.
    Una consulta por dimensión (patrón de derivación por lotes).
    """
    if not companies:
        return {}
    ids = [c.id for c in companies]

    # --- Venta: leads + reservas de estas empresas -------------------------
    leads_rows = await db.execute(
        select(Lead.id, Lead.company_id, Lead.stage).where(Lead.company_id.in_(ids))
    )
    leads_by_company: dict[int, list[tuple[int, str]]] = {}
    lead_ids: list[int] = []
    for lead_id, company_id, stage in leads_rows.all():
        leads_by_company.setdefault(company_id, []).append((lead_id, stage))
        lead_ids.append(lead_id)

    res_by_lead: dict[int, list[str]] = {}
    if lead_ids:
        res_rows = await db.execute(
            select(Reservation.lead_id, Reservation.status).where(
                Reservation.lead_id.in_(lead_ids)
            )
        )
        for lead_id, status in res_rows.all():
            res_by_lead.setdefault(lead_id, []).append(status)

    # --- Informativo: documentos + envíos alcanzados -----------------------
    doc_rows = await db.execute(
        select(Document.company_id, Document.kind).where(
            Document.company_id.in_(ids), Document.status != "anulado"
        )
    )
    informative_by_company: dict[int, set[str]] = {}
    for company_id, kind in doc_rows.all():
        informative_by_company.setdefault(company_id, set()).add(kind)

    outbound_rows = await db.execute(
        select(OutboundMessage.company_id, OutboundMessage.kind).where(
            OutboundMessage.company_id.in_(ids),
            OutboundMessage.status == "enviado",
        )
    )
    for _cid, kind in outbound_rows.all():
        if _cid is None:
            continue
        mapped = _OUTBOUND_KIND_TO_INFORMATIVE.get(kind)
        if mapped:
            informative_by_company.setdefault(_cid, set()).add(mapped)

    # «Invitación enviada» también se marca por `invited_at` (AF-04).
    for _c in companies:
        if _c.invited_at is not None:
            informative_by_company.setdefault(_c.id, set()).add("invitacion")

    # --- Seguimiento: actividades (línea de tiempo) -----------------------
    act_rows = await db.execute(
        select(
            Activity.company_id,
            Activity.type,
            Activity.occurred_at,
        )
        .where(Activity.company_id.in_(ids))
        .order_by(Activity.occurred_at.asc())
    )
    seg_counts: dict[int, int] = {}
    seg_last: dict[int, tuple[str, Any]] = {}
    for company_id, act_type, occurred_at in act_rows.all():
        seg_counts[company_id] = seg_counts.get(company_id, 0) + 1
        seg_last[company_id] = (act_type, occurred_at)

    # --- Ensamble ---------------------------------------------------------
    result: dict[int, dict[str, Any]] = {}
    for company in companies:
        lead_states = [
            _lead_sale_state(stage, res_by_lead.get(lead_id, []))
            for lead_id, stage in leads_by_company.get(company.id, [])
        ]
        sale_state = _company_sale_state(lead_states)
        last = seg_last.get(company.id)
        result[company.id] = {
            "sale_state": sale_state,
            "sale_state_label": SALE_STATE_LABELS[sale_state],
            "informative": [
                kind
                for kind in INFORMATIVE_KINDS
                if kind in informative_by_company.get(company.id, set())
            ],
            "seguimiento": {
                "activities_count": seg_counts.get(company.id, 0),
                "last_activity_type": last[0] if last else None,
                "last_activity_at": last[1] if last else None,
            },
        }
    return result
