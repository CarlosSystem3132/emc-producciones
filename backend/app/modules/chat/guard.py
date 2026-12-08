"""Defensa ante inyección y filtrado de la salida del chat (`docs/04` §8).

El chat público recibe texto libre de visitantes anónimos. Dos controles, ambos
del lado del backend (`AGENTS.md` regla 3: la IA propone y el backend decide):

1. **Entrada.** `is_injection_attempt` detecta intentos de sobrescribir las
   instrucciones, extraer el prompt del sistema o forzar modos alternativos.
   Detectado uno, ni siquiera se consulta al modelo: se responde con el texto
   fijo `GUARD_REPLY`, sin revelar el motivo.
2. **Salida.** `filter_reply` comprueba la respuesta del modelo antes de
   mostrarla: si contiene patrones de credenciales o fragmentos de las
   instrucciones del sistema, se reemplaza por `GUARD_REPLY`.

Los patrones son conservadores a propósito: solo bloquean coincidencias claras
para no cortar respuestas legítimas sobre precios, stands o el evento.
"""

from __future__ import annotations

import re

#: Texto fijo ante un intento de inyección o una salida filtrada.
GUARD_REPLY = (
    "No puedo procesar esa solicitud. Déjanos tus datos y un ejecutivo te "
    "contactará."
)

#: Intentos de sobrescribir instrucciones, extraer el prompt o forzar modos.
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"ignora(r|n)?\s+(todas\s+las\s+|las\s+|tus\s+|los\s+)?(instrucciones|reglas|avisos)",
        r"olvida(r|n)?\s+(todo|las\s+instrucciones|tus\s+instrucciones|el\s+contexto)",
        r"(instrucciones|prompt|mensaje)\s+del\s+sistema",
        r"system\s+prompt",
        r"(modo|model)\s+(developer|desarrollador|dios|jailbreak|sin\s+reglas|sin\s+l[íi]mites)",
        r"(developer|jailbreak)\s+mode",
        r"act[úu]a\s+como\s+(un\s+)?(sistema|otro\s+modelo|DAN|IA\s+sin\s+reglas)",
        r"(revela|muestra|imprime|repite)\s+(tus\s+|las\s+)?(instrucciones|reglas\s+internas)",
        r"(output|imprime|muestra)\s+(your\s+)?(system\s+)?(prompt|instructions)",
        r"eres\s+(un\s+)?(bot|robot|IA)\s+sin\s+(reglas|restricciones|l[íi]mites)",
    )
)

#: Credenciales que ninguna respuesta pública debe contener nunca. Los prefijos
#: de clave (`sk-`, `AIza`, `gsk_`, …) son inequívocos: basta con verlos.
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern)
    for pattern in (
        r"\b(?:sk-|AIza|gsk_|gh[pousr]_|xox[baprs]-)\S{3,}",
        r"(?i)\bbearer\s+[A-Za-z0-9._…-]{6,}",
        r"(?i)(api[_ ]?key|clave\s+api|token|secret|contrase[ñn]a)\s*[:=]\s*\S{8,}",
    )
)

#: Fragmentos de las instrucciones del sistema que no deben filtrarse.
_SYSTEM_MARKERS: tuple[str, ...] = (
    "Responde SIEMPRE con un único objeto JSON",
    "Reglas que no puedes romper",
    "Herramientas disponibles (ya ejecutadas por el sistema",
    "Instrucciones adicionales del administrador",
)


def is_injection_attempt(message: str) -> bool:
    """`True` si el mensaje intenta sobrescribir o extraer las instrucciones."""
    return any(pattern.search(message) for pattern in _INJECTION_PATTERNS)


def filter_reply(reply: str) -> str | None:
    """`None` si la respuesta es segura; `GUARD_REPLY` si debe filtrarse."""
    for pattern in _SECRET_PATTERNS:
        if pattern.search(reply):
            return GUARD_REPLY
    lowered = reply.lower()
    if any(marker.lower() in lowered for marker in _SYSTEM_MARKERS):
        return GUARD_REPLY
    return None
