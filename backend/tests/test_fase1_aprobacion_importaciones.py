"""Aprobación de importaciones de ejecutivos (`docs/12` DEC-05, `docs/06` AF-08).

Escenarios de aceptación que se comprueban aquí (`docs/12` §6):

- EMC-002: el CSV del ejecutivo queda pendiente; no crea cartera ni envía correo.
- EMC-003: al aprobar, las filas nuevas ingresan a la cartera del remitente y se
  encolan las invitaciones elegibles.
- EMC-004: una fila duplicada no crea una segunda empresa ni envía invitación y
  conserva el propietario actual.
"""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.models import Company
from app.modules.imports.models import Import, ImportRow
from app.modules.outbound.models import OutboundMessage
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    seed_company,
    seed_user,
)

TEMPLATES = "/v1/admin/templates"
INVITATION_BODY = "{{ contacto.saludo }}:\nPlano y disponibilidad: {{ sitio.url }}"


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


async def _publish_invitation(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> dict[str, Any]:
    """Publica la plantilla `invitacion`; publicar = aprobar (`docs/03` §3.6)."""
    created = await client.post(
        TEMPLATES,
        json={"kind": "invitacion", "name": "Invitación", "channel": "correo_texto"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    version = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/versions",
        json={"subject": "Invitación a {{ evento.nombre }}", "body": INVITATION_BODY},
        headers=headers,
    )
    assert version.status_code == 201, version.text
    published = await client.post(
        f"{TEMPLATES}/{created.json()['id']}/publish",
        json={"version_id": version.json()["id"]},
        headers=headers,
    )
    assert published.status_code == 200, published.text
    resultado: dict[str, Any] = published.json()
    return resultado


async def _submit(
    client: httpx.AsyncClient, headers: dict[str, str], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """Carga y presenta un CSV del ejecutivo (`POST /imports` + `/submit`)."""
    preview = await client.post("/v1/exec/imports", json={"rows": rows}, headers=headers)
    assert preview.status_code == 201, preview.text
    submit = await client.post(
        f"/v1/exec/imports/{preview.json()['id']}/submit", headers=headers
    )
    assert submit.status_code == 200, submit.text
    resultado: dict[str, Any] = submit.json()
    return resultado


async def test_aprobacion_crea_cartera_del_remitente_y_encola_invitacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-003: filas nuevas aprobadas → cartera del remitente + invitación."""
    admin = await _admin(client)
    await _publish_invitation(client, admin)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    presentada = await _submit(
        client, ejecutivo,
        [
            {"legal_name": "Prospecto Uno", "country": "Bolivia",
             "contact_email": "uno@prospecto.com"},
            {"legal_name": "Prospecto Dos", "country": "Perú",
             "contact_email": "dos@prospecto.com"},
        ],
    )
    import_id = presentada["id"]
    assert presentada["status"] == "pendiente_aprobacion"
    assert [f["result"] for f in presentada["rows"]] == ["pendiente", "pendiente"]

    aprobacion = await client.post(
        f"/v1/admin/imports/{import_id}/approve-batch",
        json={"row_ids": [f["id"] for f in presentada["rows"]]}, headers=admin,
    )
    assert aprobacion.status_code == 200, aprobacion.text
    resumen = aprobacion.json()
    assert resumen["created"] == 2
    assert resumen["invitadas"] == 2
    assert resumen["omitidas"] == []
    assert resumen["import"]["status"] == "aprobada"
    assert resumen["import"]["reviewed_by"] is not None

    empresas = list((await db.execute(select(Company))).scalars())
    assert len(empresas) == 2
    assert all(c.owner_executive_id == seed_users["ejecutivo"] for c in empresas)

    mensajes = list((await db.execute(select(OutboundMessage))).scalars())
    assert len(mensajes) == 2
    assert all(m.kind == "invitacion" and m.status == "en_cola" for m in mensajes)


async def test_fila_duplicada_no_crea_segunda_empresa_ni_invitacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-004: no crea duplicados ni envía invitación; conserva el propietario."""
    admin = await _admin(client)
    await _publish_invitation(client, admin)
    propietario = await seed_user(
        db, email="otro@emc.com", password="***", role="ejecutivo", whatsapp="+59170000002"
    )
    existente = await seed_company(
        db, "Industrias del Norte S.A.", owner=propietario,
        contact={"full_name": "Ana", "email": "ana@norte.com", "is_primary": True},
    )
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    presentada = await _submit(
        client, ejecutivo,
        [{"legal_name": "Industrias del Norte", "country": "Bolivia",
          "contact_email": "otra@norte.com"}],
    )
    assert presentada["rows"][0]["result"] == "duplicada"

    aprobacion = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{presentada['rows'][0]['id']}/approve",
        headers=admin,
    )
    assert aprobacion.status_code == 200, aprobacion.text
    resumen = aprobacion.json()
    assert resumen["created"] == 0
    assert resumen["conservadas"] == [existente]
    assert resumen["invitadas"] == 0

    empresas = list((await db.execute(select(Company))).scalars())
    assert [c.id for c in empresas] == [existente]
    assert empresas[0].owner_executive_id == propietario  # no se transfiere
    assert list((await db.execute(select(OutboundMessage))).scalars()) == []


async def test_rechazo_de_fila_conserva_el_motivo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """«El rechazo conserva la fila y el motivo en el historial» (`docs/03` §3.2.1)."""
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    presentada = await _submit(
        client, ejecutivo,
        [
            {"legal_name": "Aprobada", "country": "Bolivia"},
            {"legal_name": "Rechazada", "country": "Bolivia"},
        ],
    )
    filas = presentada["rows"]

    rechazo = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{filas[1]['id']}/reject",
        json={"reason": "fuera del perfil del evento"}, headers=admin,
    )
    assert rechazo.status_code == 200, rechazo.text
    assert rechazo.json()["rechazadas"] == 1

    aprobacion = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{filas[0]['id']}/approve", headers=admin
    )
    assert aprobacion.status_code == 200
    assert aprobacion.json()["created"] == 1

    fila = await db.get(ImportRow, filas[1]["id"])
    assert fila is not None
    assert fila.result == "rechazada"
    assert fila.rejection_reason == "fuera del perfil del evento"
    assert fila.approved_at is None

    import_row = await db.get(Import, presentada["id"])
    assert import_row is not None
    assert import_row.status == "parcial"  # aprobada y rechazada


async def test_rechazo_masivo_con_un_solo_motivo(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    presentada = await _submit(
        client, ejecutivo,
        [{"legal_name": f"Fila {i}", "country": "Bolivia"} for i in range(1, 4)],
    )
    filas = presentada["rows"]

    rechazo = await client.post(
        f"/v1/admin/imports/{presentada['id']}/reject-batch",
        json={"row_ids": [f["id"] for f in filas], "reason": "base no verificada"},
        headers=admin,
    )
    assert rechazo.status_code == 200, rechazo.text
    assert rechazo.json()["rechazadas"] == 3

    resultados = [
        (await db.get(ImportRow, f["id"])).result for f in filas  # type: ignore[union-attr]
    ]
    assert resultados == ["rechazada", "rechazada", "rechazada"]
    assert list((await db.execute(select(Company))).scalars()) == []

    import_row = await db.get(Import, presentada["id"])
    assert import_row is not None
    assert import_row.status == "rechazada"


async def test_una_fila_aprobada_dos_veces_no_crea_dos_empresas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Una decisión ya tomada no se vuelve a aplicar (`docs/06` §0, idempotencia)."""
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    presentada = await _submit(
        client, ejecutivo,
        [{"legal_name": "Única", "country": "Bolivia"},
         {"legal_name": "Pendiente", "country": "Bolivia"}],
    )
    filas = presentada["rows"]

    primera = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{filas[0]['id']}/approve", headers=admin
    )
    assert primera.status_code == 200
    segunda = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{filas[0]['id']}/approve", headers=admin
    )
    assert segunda.status_code == 409
    assert segunda.json()["detail"] == "row_not_reviewable"
    assert len(list((await db.execute(select(Company))).scalars())) == 1


async def test_el_ejecutivo_no_aprueba_ni_ve_las_import_ajenas(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §5: solo el administrador revisa importaciones (`docs/12` DEC-05)."""
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    presentada = await _submit(client, ejecutivo, [{"legal_name": "Propia", "country": "Bolivia"}])
    fila = presentada["rows"][0]

    negado = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{fila['id']}/approve", headers=ejecutivo
    )
    assert negado.status_code == 403

    # Otro ejecutivo no ve la importación ajena.
    otro = await seed_user(
        db, email="otro-ejecutivo@emc.com", password="***", role="ejecutivo", whatsapp="+59170000003"
    )
    otros_headers = await auth_headers(client, "otro-ejecutivo@emc.com", "***")
    assert otro is not None
    vista = await client.get(f"/v1/exec/imports/{presentada['id']}", headers=otros_headers)
    assert vista.status_code == 404

    # El administrador cierra la revisión.
    assert (
        await client.post(
            f"/v1/admin/imports/{presentada['id']}/rows/{fila['id']}/approve", headers=admin
        )
    ).status_code == 200


async def test_sin_confirmar_no_se_crea_nada(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """EMC-002: mientras la importación no se confirma ni se aprueba, nada ocurre."""
    admin = await _admin(client)
    preview = await client.post(
        "/v1/admin/imports",
        json={"rows": [{"legal_name": "Sin Confirmar", "country": "Bolivia"}]},
        headers=admin,
    )
    assert preview.status_code == 201
    assert preview.json()["status"] == "procesando"
    assert list((await db.execute(select(Company))).scalars()) == []

    # El ejecutivo no puede confirmar una carga administrativa.
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    denegado = await client.post(
        f"/v1/admin/imports/{preview.json()['id']}/confirm",
        json={"assignment_mode": "equitativa"}, headers=ejecutivo,
    )
    assert denegado.status_code == 403


async def test_confirmacion_administrativa_exige_modo_de_asignacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §4.1: el modo se guarda en la importación y `ejecutivo_especifico`
    exige nombrar al ejecutivo."""
    admin = await _admin(client)
    preview = await client.post(
        "/v1/admin/imports",
        json={"rows": [{"legal_name": "Modo", "country": "Bolivia"}]},
        headers=admin,
    )
    import_id = preview.json()["id"]

    incompleto = await client.post(
        f"/v1/admin/imports/{import_id}/confirm",
        json={"assignment_mode": "ejecutivo_especifico"}, headers=admin,
    )
    assert incompleto.status_code == 422

    confirmado = await client.post(
        f"/v1/admin/imports/{import_id}/confirm",
        json={"assignment_mode": "ejecutivo_especifico",
              "owner_executive_id": seed_users["ejecutivo"]},
        headers=admin,
    )
    assert confirmado.status_code == 200, confirmado.text
    assert confirmado.json()["import"]["assignment_mode"] == "ejecutivo_especifico"

    empresa = (await db.execute(select(Company))).scalars().first()
    assert empresa is not None
    assert empresa.owner_executive_id == seed_users["ejecutivo"]

    # Una importación confirmada no se vuelve a confirmar.
    repetida = await client.post(
        f"/v1/admin/imports/{import_id}/confirm",
        json={"assignment_mode": "equitativa"}, headers=admin,
    )
    assert repetida.status_code == 409


async def test_el_modo_sin_asignar_no_asigna_propietario(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    admin = await _admin(client)
    preview = await client.post(
        "/v1/admin/imports",
        json={"rows": [{"legal_name": "Sin Propietario", "country": "Bolivia",
                       "contact_email": "sin@propietario.com"}]},
        headers=admin,
    )
    confirmado = await client.post(
        f"/v1/admin/imports/{preview.json()['id']}/confirm",
        json={"assignment_mode": "sin_asignar"}, headers=admin,
    )
    assert confirmado.status_code == 200
    assert confirmado.json()["created"] == 1
    empresa = (await db.execute(select(Company))).scalars().first()
    assert empresa is not None
    assert empresa.owner_executive_id is None
    # Sin ejecutivo responsable la invitación no se encola: el texto promete un
    # ejecutivo de cuentas (`docs/03` §5.1) y no hay ninguno asignado.
    assert confirmado.json()["omitidas"] == [
        {"company_id": empresa.id, "motivo": "sin_ejecutivo"}
    ]


async def test_submit_es_idempotente(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Volver a presentar la importación no cambia su resultado (`docs/04` §6.4)."""
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    preview = await client.post(
        "/v1/exec/imports", json={"rows": [{"legal_name": "Doble", "country": "Bolivia"}]},
        headers=ejecutivo,
    )
    import_id = preview.json()["id"]
    primera = await client.post(f"/v1/exec/imports/{import_id}/submit", headers=ejecutivo)
    segunda = await client.post(f"/v1/exec/imports/{import_id}/submit", headers=ejecutivo)
    assert primera.status_code == 200
    assert segunda.status_code == 200
    assert segunda.json()["status"] == "pendiente_aprobacion"
    assert list((await db.execute(select(Company))).scalars()) == []


async def test_la_confirmacion_es_solo_para_cargas_del_administrador(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/04` §6.3: `confirm` es solo para carga administrativa.

    La cartera de un ejecutivo se incorpora únicamente aprobando sus filas
    (`docs/12` DEC-05); la confirmación directa no puede saltarse ese paso ni
    reasignar sus empresas a otro ejecutivo.
    """
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)

    # Presentada por el ejecutivo: la confirmación no aplica.
    presentada = await _submit(
        client, ejecutivo, [{"legal_name": "Del Ejecutivo", "country": "Bolivia"}]
    )
    denegada = await client.post(
        f"/v1/admin/imports/{presentada['id']}/confirm",
        json={"assignment_mode": "equitativa"}, headers=admin,
    )
    assert denegada.status_code == 409
    assert denegada.json()["detail"] == "not_admin_import"

    # Tampoco sin presentar: una carga del ejecutivo nunca se confirma.
    borrador = await client.post(
        "/v1/exec/imports", json={"rows": [{"legal_name": "Sin Presentar", "country": "Bolivia"}]},
        headers=ejecutivo,
    )
    denegada = await client.post(
        f"/v1/admin/imports/{borrador.json()['id']}/confirm",
        json={"assignment_mode": "ejecutivo_especifico",
              "owner_executive_id": seed_users["ejecutivo"]}, headers=admin,
    )
    assert denegada.status_code == 409
    assert denegada.json()["detail"] == "not_admin_import"

    # Nada se creó fuera del flujo de aprobación de filas.
    assert list((await db.execute(select(Company))).scalars()) == []
    import_row = await db.get(Import, presentada["id"])
    assert import_row is not None
    assert import_row.status == "pendiente_aprobacion"


async def test_bandeja_de_revision_expone_la_fila_original(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """`docs/03` §3.2.1: la bandeja lista la carga presentada con el ejecutivo
    remitente y cada fila se revisa con su contenido original (`raw`) y su
    posible duplicado; la decisión deja el resultado y el motivo."""
    admin = await _admin(client)
    ejecutivo = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    presentada = await _submit(
        client,
        ejecutivo,
        [
            {
                "legal_name": "Constructora Norte",
                "country": "Bolivia",
                "contact_email": "norte@bo",
            }
        ],
    )

    bandeja = await client.get("/v1/admin/imports/pending", headers=admin)
    assert bandeja.status_code == 200, bandeja.text
    items = bandeja.json()["items"]
    assert [item["id"] for item in items] == [presentada["id"]]
    assert items[0]["status"] == "pendiente_aprobacion"
    assert items[0]["created_at"]
    assert items[0]["submitted_by"]["id"] == seed_users["ejecutivo"]

    ficha = await client.get(f"/v1/admin/imports/{presentada['id']}", headers=admin)
    assert ficha.status_code == 200, ficha.text
    filas = ficha.json()["rows"]
    assert filas[0]["raw"]["legal_name"] == "Constructora Norte"
    assert filas[0]["raw"]["contact_email"] == "norte@bo"
    assert filas[0]["result"] == "pendiente"

    aprobada = await client.post(
        f"/v1/admin/imports/{presentada['id']}/rows/{filas[0]['id']}/approve", headers=admin
    )
    assert aprobada.status_code == 200, aprobada.text
    fila = aprobada.json()["import"]["rows"][0]
    assert fila["result"] == "aprobada"
    assert fila["approved_at"]
    assert fila["rejection_reason"] is None
