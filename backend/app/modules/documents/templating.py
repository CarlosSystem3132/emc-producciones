"""Variables, bloques y render de textos de plantillas (`docs/07` §5 y §6).

Reglas del editor de bloques (`docs/07` §6):

1. Se puede editar cualquier bloque salvo los `locked`; editar uno bloqueado se
   rechaza con `block_locked` y un bloque inexistente con `block_unknown`.
2. Las variables son fichas no editables; se rechaza la sintaxis de plantilla
   (`{% %}`) y toda variable fuera de la lista blanca.
3. `texto` escapa todo el HTML; `texto_formato` y `clausula` conservan solo el
   formato básico (párrafos, negrita, cursiva y listas).

El render usa Jinja2 en sandbox con `StrictUndefined`: una variable faltante es un
error que indica cuál falta, no un hueco silencioso (`docs/07` §7).
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

from jinja2 import StrictUndefined, TemplateSyntaxError, UndefinedError
from jinja2.sandbox import SandboxedEnvironment

from app.core.errors import ProblemError

BLOCK_TEXTO = "texto"
BLOCK_TEXTO_FORMATO = "texto_formato"
BLOCK_CLAUSULA = "clausula"
BLOCK_TYPES = (BLOCK_TEXTO, BLOCK_TEXTO_FORMATO, BLOCK_CLAUSULA)

#: Lista blanca de variables editables (`docs/07` §5).
ALLOWED_VARIABLES: frozenset[str] = frozenset(
    {
        "moneda",
        "empresa.razon_social", "empresa.nit", "empresa.rubro",
        "empresa.ciudad", "empresa.pais",
        "contacto.nombre", "contacto.cargo", "contacto.saludo",
        "contacto.correo", "contacto.whatsapp",
        "stand.codigo", "stand.zona", "stand.tipo", "stand.area_m2",
        "stand.precio_base", "stand.precio_m2", "stand.beneficios_estandar",
        "paquete.nombre", "paquete.precio", "paquete.beneficios",
        "total.precio_stand", "total.precio_paquete", "total.precio_aplicado",
        "total.descuento", "total.final",
        "ejecutivo.nombre", "ejecutivo.cargo", "ejecutivo.whatsapp", "ejecutivo.correo",
        "evento.nombre", "evento.fecha", "evento.fecha_larga", "evento.anio", "evento.lugar",
        "documento.codigo", "documento.fecha_emision",
        "documento.fecha_emision_larga", "documento.validez_hasta",
        "bloqueo.minutos",
        "remitente.razon_social", "remitente.nit", "remitente.datos_legales",
        "remitente.correo", "remitente.direccion", "remitente.contacto",
        "remitente.area", "remitente.ciudad", "remitente.whatsapp",
        "remitente.telefono_fijo",
        "sitio.url",
        "condiciones.vigencia", "condiciones.pago",
    }
)

_VARIABLE_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z_0-9]*(\.[a-zA-Z_][a-zA-Z_0-9]*)*$")

_ALLOWED_TAGS = frozenset({"p", "br", "strong", "em", "b", "i", "ul", "ol", "li"})
_DROPPED_WITH_CONTENT = frozenset({"script", "style"})


def normalize_plain_text(body: Any) -> str | None:
    """Devuelve texto plano; acepta el formato histórico `{parrafos: [...]}`."""
    if isinstance(body, str):
        return body
    if (
        isinstance(body, dict)
        and set(body) == {"parrafos"}
        and isinstance(body["parrafos"], list)
        and all(isinstance(paragraph, str) for paragraph in body["parrafos"])
    ):
        return "\n\n".join(body["parrafos"])
    return None


def validate_text(text: str) -> None:
    """Rechaza `{% %}` y variables fuera de la lista blanca (`docs/07` §6.3)."""
    if "{%" in text or "{#" in text or "%}" in text:
        raise ProblemError(422, "template_syntax")
    for expression in _VARIABLE_RE.findall(text):
        name = expression.strip()
        if not _NAME_RE.match(name) or name not in ALLOWED_VARIABLES:
            raise ProblemError(422, "variable_not_allowed", variable=name)


def used_variables(text: str) -> list[str]:
    """Variables usadas en el texto, en orden y sin repetir."""
    seen: dict[str, None] = {}
    for expression in _VARIABLE_RE.findall(text):
        name = expression.strip()
        if name in ALLOWED_VARIABLES:
            seen.setdefault(name, None)
    return list(seen)


def _missing_variable(name: str) -> ProblemError:
    return ProblemError(422, "missing_variable", variable=name)


def _check_available(text: str, context: dict[str, Any]) -> None:
    """Comprueba que cada variable exista en el contexto; `None` se muestra vacío."""
    for expression in _VARIABLE_RE.findall(text):
        name = expression.strip()
        if not _NAME_RE.match(name):
            continue
        node: Any = context
        for part in name.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                raise _missing_variable(name)


def _clean(context: dict[str, Any]) -> dict[str, Any]:
    """Los `None` opcionales (cargo, ciudad…) se muestran vacíos, no «None»."""
    return {
        key: _clean(value) if isinstance(value, dict) else ("" if value is None else value)
        for key, value in context.items()
    }


def render_string(text: str, context: dict[str, Any], *, autoescape: bool = True) -> str:
    """Renderiza un texto con variables; `missing_variable` si falta alguna."""
    validate_text(text)
    _check_available(text, context)
    environment = SandboxedEnvironment(undefined=StrictUndefined, autoescape=autoescape)
    try:
        return environment.from_string(text).render(**_clean(context))
    except UndefinedError as exc:
        raise ProblemError(422, "missing_variable", variable=str(exc)) from exc
    except TemplateSyntaxError as exc:  # pragma: no cover - ya validado arriba
        raise ProblemError(422, "template_syntax") from exc


class _Sanitizer(HTMLParser):
    """Conserva solo el formato básico de `texto_formato` y `clausula`."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROPPED_WITH_CONTENT:
            self._skip += 1
        elif self._skip == 0 and tag in _ALLOWED_TAGS:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROPPED_WITH_CONTENT:
            self._skip = max(self._skip - 1, 0)
        elif self._skip == 0 and tag in _ALLOWED_TAGS:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            self.parts.append(html.escape(data, quote=False))


def sanitize_html(raw: str) -> str:
    """Elimina etiquetas y atributos fuera de la lista permitida (`docs/07` §6)."""
    parser = _Sanitizer()
    parser.feed(raw)
    parser.close()
    return "".join(parser.parts)


def _plain_paragraphs(text: str) -> str:
    """Texto plano → párrafos HTML escapados (`docs/07` §6, tipo `texto`)."""
    escaped = html.escape(text, quote=False)
    paragraphs = [chunk.strip() for chunk in escaped.split("\n\n") if chunk.strip()]
    return "".join(f"<p>{chunk.replace(chr(10), '<br>')}</p>" for chunk in paragraphs)


def normalize_blocks(body: Any) -> list[dict[str, Any]]:
    """Cuerpo de plantilla PDF → lista de bloques validados."""
    if not isinstance(body, list) or not all(isinstance(block, dict) for block in body):
        raise ProblemError(422, "block_unknown")
    blocks: list[dict[str, Any]] = []
    for block in body:
        block_id = block.get("id")
        block_type = block.get("tipo")
        content = block.get("contenido")
        if block_id is None or block_type not in BLOCK_TYPES or not isinstance(content, str):
            raise ProblemError(422, "block_unknown", block=str(block_id))
        blocks.append(
            {
                "id": block_id,
                "tipo": block_type,
                "contenido": content,
                "locked": bool(block.get("locked", False)),
            }
        )
    return blocks


def apply_edits(
    blocks: list[dict[str, Any]],
    edits: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Aplica las ediciones del usuario; `block_locked` / `block_unknown` (`docs/07` §6.1)."""
    if not edits:
        return blocks
    by_id = {block["id"]: block for block in blocks}
    result = [dict(block) for block in blocks]
    for edit in edits:
        target = by_id.get(edit.get("id"))
        if target is None:
            raise ProblemError(422, "block_unknown", block=str(edit.get("id")))
        content = edit.get("contenido")
        if not isinstance(content, str):
            raise ProblemError(422, "block_unknown", block=str(edit.get("id")))
        if target.get("locked") and content != target["contenido"]:
            raise ProblemError(422, "block_locked", block=str(target["id"]))
        next_block = next(item for item in result if item["id"] == target["id"])
        next_block["contenido"] = content
    return result


def blocks_to_html(blocks: list[dict[str, Any]], context: dict[str, Any]) -> str:
    """Renderiza los bloques ya editados y los une en `cuerpo_html`."""
    rendered: list[str] = []
    for block in blocks:
        content = block["contenido"]
        if block["tipo"] == BLOCK_TEXTO:
            rendered.append(_plain_paragraphs(render_string(content, context, autoescape=False)))
        else:
            rendered.append(sanitize_html(render_string(content, context)))
    return "".join(rendered)
