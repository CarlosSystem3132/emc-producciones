"""Fase 4 — chat público solo con preguntas frecuentes (`docs/06` AF-06,
`docs/03` §1.4 y §3.10, `docs/04` §7).

Criterios que se comprueban aquí (`docs/06` §5, `docs/04` §7 y `docs/01` §3):

- AF-06: el chat responde **solo** desde las preguntas frecuentes; sin
  coincidencia responde con el mensaje fijo configurado y ofrece dejar datos.
- AF-06: límite de 20 mensajes por IP cada 10 minutos.
- `docs/01` §3: **no hay IA en el proyecto**; no existen proveedores ni
  respuestas generadas por modelo.
- AF-06: al crearse el lead se vincula la conversación.
- AF-05 (constancia): sin stands no se envía correo de constancia.
"""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat.models import ChatMessage, Conversation
from app.modules.faq.models import FaqItem
from app.modules.leads.models import Lead
from app.modules.outbound.models import OutboundMessage
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, auth_headers

FAQ = "/v1/admin/faq"
CHAT = "/v1/public/chat"
CHAT_CONFIG = "/v1/admin/chat/config"
CONVERSATIONS = "/v1/admin/conversations"


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


_ip_counter = 0


def _ip(_name: str) -> dict[str, str]:
    """IP única por prueba: la ventana del límite de tasa vive en el proceso."""
    global _ip_counter
    _ip_counter += 1
    return {"X-Forwarded-For": f"10.9.{_ip_counter // 250}.{_ip_counter % 250}"}


async def _post_chat(
    client: httpx.AsyncClient,
    message: str,
    *,
    session_id: str = "sesion-de-prueba-0001",
    ip_name: str = "chat",
) -> httpx.Response:
    return await client.post(
        CHAT,
        json={"session_id": session_id, "message": message},
        headers=_ip(f"{ip_name}-{session_id}-{message}"),
    )


# ---------------------------------------------------------------------------
# Preguntas frecuentes (docs/03 §3.10)
# ---------------------------------------------------------------------------


async def test_faq_crud_y_permisos(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    created = await client.post(
        FAQ,
        json={
            "question": "¿Cuánto cuesta un stand?",
            "answer": "El stand base cuesta 882 dólares.",
            "keywords": ["precio", "costo"],
            "language": "es",
            "active": True,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    faq_id = created.json()["id"]

    listed = await client.get(FAQ, headers=headers)
    assert [item["id"] for item in listed.json()["items"]] == [faq_id]

    patched = await client.patch(
        f"{FAQ}/{faq_id}", json={"keywords": ["tarifa"]}, headers=headers
    )
    assert patched.status_code == 200
    assert patched.json()["keywords"] == ["tarifa"]

    anonymous = await client.get(FAQ)
    assert anonymous.status_code == 401

    deleted = await client.delete(f"{FAQ}/{faq_id}", headers=headers)
    assert deleted.status_code == 204
    assert (await db.execute(select(FaqItem))).scalars().all() == []


async def test_faq_busqueda_por_texto_completo_y_palabra_clave(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await client.post(
        FAQ,
        json={
            "question": "¿Cuánto cuesta un stand?",
            "answer": "El stand base cuesta 882 dólares.",
            "keywords": ["tarifa"],
            "active": True,
        },
        headers=headers,
    )
    await client.post(
        FAQ,
        json={
            "question": "¿Dónde se realiza el evento?",
            "answer": "En el Recinto Ferial de El Alto.",
            "keywords": ["ubicacion"],
            "active": True,
        },
        headers=headers,
    )

    # Texto completo: coincide con la primera entrada.
    tested = await client.post(
        f"{FAQ}/1/test", json={"question": "cuanto cuesta un stand"}, headers=headers
    )
    assert tested.status_code == 200, tested.text
    assert tested.json()["matched"] is True

    # Palabra clave marcada por el administrador: también resuelve.
    by_keyword = await client.post(
        f"{FAQ}/1/test", json={"question": "¿cuál es la tarifa?"}, headers=headers
    )
    assert by_keyword.json()["matched"] is True

    # Otra entrada responde a otra consulta.
    other = await client.post(
        f"{FAQ}/2/test", json={"question": "donde queda el evento"}, headers=headers
    )
    assert other.json()["matched"] is True


# ---------------------------------------------------------------------------
# Chat público (AF-06)
# ---------------------------------------------------------------------------


async def test_chat_responde_desde_preguntas_frecuentes(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await client.post(
        FAQ,
        json={
            "question": "¿Cuánto cuesta un stand?",
            "answer": "El stand base cuesta 882 dólares.",
            "keywords": ["tarifa"],
            "active": True,
        },
        headers=headers,
    )

    response = await _post_chat(client, "¿cuál es la tarifa del stand?", ip_name="faq")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["respuesta"] == "El stand base cuesta 882 dólares."
    assert body["intencion"] == "faq"
    assert body["accion_ui"] == "ninguna"
    assert body["derivada"] is False
    assert body["sugerencias"] == [
        "Precios",
        "Paquetes",
        "Ver plano",
        "Hablar con un ejecutivo",
    ]

    conversation = await db.get(Conversation, body["conversation_id"])
    assert conversation is not None and conversation.intent == "faq"
    messages = (
        await db.execute(
            select(ChatMessage).where(ChatMessage.conversation_id == conversation.id)
        )
    ).scalars().all()
    assert [message.role for message in messages] == ["usuario", "asistente"]


async def test_chat_sin_coincidencia_responde_texto_fijo_y_ofrece_dejar_datos(
    client: httpx.AsyncClient,
) -> None:
    """AF-06: sin coincidencia en el FAQ se responde con el mensaje fijo."""
    response = await _post_chat(
        client, "¿tienen descuentos para ferias?", ip_name="sin-ia"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["respuesta"].startswith("En este momento no puedo responder")
    assert body["accion_ui"] == "abrir_formulario"
    assert body["derivada"] is True


async def test_chat_no_tiene_ia(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    """`docs/01` §3: no hay IA en el proyecto; el chat solo responde FAQ.

    Comprueba que la configuración del chat no expone prompt, reglas ni
    proveedores y que las rutas de proveedores de IA ya no existen.
    """
    headers = await _admin(client)
    config = await client.get(CHAT_CONFIG, headers=headers)
    assert config.status_code == 200
    keys = set(config.json())
    assert keys <= {"limites", "mensaje_sin_ia"}
    assert not keys & {"prompt", "reglas", "habilitado", "proveedores"}

    for path in ("/v1/admin/llm/providers",):
        missing = await client.get(path, headers=headers)
        assert missing.status_code == 404, missing.text

    saved = await client.put(
        CHAT_CONFIG,
        json={"prompt": "instrucciones de un modelo"},
        headers=headers,
    )
    assert saved.status_code == 422, saved.text


async def test_chat_limitado_por_ip(client: httpx.AsyncClient) -> None:
    headers = {"X-Forwarded-For": "10.77.1.20"}
    for _ in range(20):
        response = await client.post(
            CHAT,
            json={"session_id": "sesion-limite-00001", "message": "hola"},
            headers=headers,
        )
        assert response.status_code == 200
    limited = await client.post(
        CHAT,
        json={"session_id": "sesion-limite-00001", "message": "hola"},
        headers=headers,
    )
    assert limited.status_code == 429


async def test_chat_rechaza_mensajes_demasiado_largos(client: httpx.AsyncClient) -> None:
    response = await _post_chat(client, "a" * 501, ip_name="largo")
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Panel «Chat y FAQ» (docs/03 §3.10)
# ---------------------------------------------------------------------------


async def test_config_del_chat_se_guarda_y_valida(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    current = await client.get(CHAT_CONFIG, headers=headers)
    assert current.status_code == 200
    assert set(current.json()) == {"limites", "mensaje_sin_ia"}

    saved = await client.put(
        CHAT_CONFIG,
        json={
            "limites": {"max_caracteres": 300, "mensajes_por_ip": 5, "ventana_minutos": 2},
            "mensaje_sin_ia": "Sin coincidencia: déjanos tus datos.",
        },
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["limites"]["max_caracteres"] == 300

    reused = await client.get(CHAT_CONFIG, headers=headers)
    assert reused.json()["mensaje_sin_ia"] == "Sin coincidencia: déjanos tus datos."

    invalid = await client.put(
        CHAT_CONFIG, json={"limites": {"max_caracteres": 300}, "desconocido": 1}, headers=headers
    )
    assert invalid.status_code == 422


async def test_conversaciones_se_listan_se_abren_y_se_convierten_en_lead(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    headers = await _admin(client)
    await client.post(
        FAQ,
        json={
            "question": "¿Cuánto cuesta un stand?",
            "answer": "El stand base cuesta 882 dólares.",
            "keywords": ["tarifa"],
            "active": True,
        },
        headers=headers,
    )
    answered = await _post_chat(client, "¿cuál es la tarifa?", ip_name="conv")
    conversation_id = answered.json()["conversation_id"]

    listed = await client.get(CONVERSATIONS, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["items"][0]["id"] == conversation_id

    detail = await client.get(f"{CONVERSATIONS}/{conversation_id}", headers=headers)
    assert detail.status_code == 200
    assert [row["role"] for row in detail.json()["messages"]] == ["usuario", "asistente"]

    converted = await client.post(
        f"{CONVERSATIONS}/{conversation_id}/to-lead",
        json={
            "empresa": "Constructora El Alto SRL",
            "correo": "contacto@elalto.bo",
            "rubro": "Otro",
            "pais": "Bolivia",
            "whatsapp": "+59170000002",
        },
        headers=headers,
    )
    assert converted.status_code == 201, converted.text
    lead_id = converted.json()["lead_id"]

    conversation = await db.get(Conversation, conversation_id)
    assert conversation is not None
    assert conversation.lead_id == lead_id
    assert conversation.status == "derivada"
    lead = await db.get(Lead, lead_id)
    assert lead is not None and lead.origin == "chat"

    repeated = await client.post(
        f"{CONVERSATIONS}/{conversation_id}/to-lead",
        json={
            "empresa": "Constructora El Alto SRL",
            "correo": "contacto@elalto.bo",
            "rubro": "Otro",
            "pais": "Bolivia",
            "whatsapp": "+59170000002",
        },
        headers=headers,
    )
    assert repeated.status_code == 409


def test_estado_publico_del_chat_consulta_bloqueos_vencidos() -> None:
    """El chat usa la misma fuente de estados públicos que el plano del sitio
    (`docs/03` §0): un bloqueo vencido se publica Disponible, no Reservado."""
    from datetime import UTC, datetime, timedelta

    from app.modules.stands.models import Stand
    from app.modules.stands.service import public_display_status

    vencido = Stand(
        code="A-01",
        status="bloqueado_temporal",
        hold_expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    vigente = Stand(
        code="A-02",
        status="bloqueado_temporal",
        hold_expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    reservado = Stand(code="A-03", status="reservado")
    vendido = Stand(code="A-04", status="vendido")
    disponible = Stand(code="A-05", status="disponible")

    assert public_display_status(vencido) == "disponible"
    assert public_display_status(vigente) == "reservado"
    assert public_display_status(reservado) == "reservado"
    assert public_display_status(vendido) == "vendido"
    assert public_display_status(disponible) == "disponible"


async def test_solicitud_publica_vincula_la_conversacion(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """AF-06 (`docs/06` §2): al crearse el lead se vincula la conversación."""
    answered = await _post_chat(
        client, "quiero información para exponer", ip_name="vinculo", session_id="sesion-vinculo-01"
    )
    conversation_id = answered.json()["conversation_id"]

    request = await client.post(
        "/v1/public/requests",
        json={
            "empresa": "Urbanizaciones Sur SA",
            "correo": "ventas@sur.bo",
            "rubro": "Otro",
            "pais": "Bolivia",
            "whatsapp": "+59170000003",
            "conversation_id": conversation_id,
        },
        headers={**_ip("vinculo-request"), "Idempotency-Key": "clave-vinculo-0001"},
    )
    assert request.status_code == 201, request.text

    conversation = await db.get(Conversation, conversation_id)
    assert conversation is not None
    assert conversation.status == "derivada"
    assert conversation.lead_id == request.json()["lead_id"]


async def test_solicitud_sin_stands_no_envia_correo_de_constancia(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """AF-01 (`docs/06` §2): sin stands solo se avisa al ejecutivo."""
    request = await client.post(
        "/v1/public/requests",
        json={
            "empresa": "Maquinaria Pesada Andina",
            "correo": "info@andina.bo",
            "rubro": "Otro",
            "pais": "Bolivia",
            "whatsapp": "+59170000004",
        },
        headers={**_ip("sin-stands"), "Idempotency-Key": "clave-sin-stands-01"},
    )
    assert request.status_code == 201, request.text
    assert request.json()["constancia_url"] is None

    messages = (await db.execute(select(OutboundMessage))).scalars().all()
    assert [message.kind for message in messages] == ["interno"]
