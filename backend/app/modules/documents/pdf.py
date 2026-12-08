"""Render de documentos EXPOINCO (`docs/07` §7).

Referencia de implementación: `design/render_test.py`, que el dueño validó con las
muestras de `design/samples/`. Las reglas que se conservan son las del documento:

1. Jinja2 en **sandbox** con `StrictUndefined`: una variable faltante es un error,
   no un hueco silencioso.
2. WeasyPrint con `SafeFetcher`: solo lee archivos dentro del directorio de layouts
   y **bloquea la red**. Desde WeasyPrint 68 el `url_fetcher` es una clase.
3. El documento debe caber en **una sola página**; si no cabe se rechaza con
   `DocumentOverflowError` (no se recorta ni pasa a una hoja siguiente).
4. Las fuentes se incrustan: el PDF no necesita internet.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import weasyprint
import weasyprint.urls
from jinja2 import FileSystemLoader, StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from app.core.config import get_settings

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

PAGE_LETTER = "letter"
PAGE_A4 = "A4"


class DocumentOverflowError(Exception):
    """El cuerpo no cabe en una hoja (`document_overflow` en la API)."""


class SafeFetcher(weasyprint.urls.URLFetcher):  # type: ignore[misc]  # weasyprint sin tipos
    """Solo permite leer archivos **dentro** del directorio de layouts.

    Incompatible con el HTML original: ahí se permitían recursos externos. Aquí el
    PDF se genera sin red (`docs/07` §7.6).
    """

    def __init__(self, base_dir: Path) -> None:
        # `data` se permite para el logo del tema (data URI, sin red, `docs/03` §3.6).
        super().__init__(allowed_protocols={"file", "data"})
        self._base = base_dir.resolve().as_uri()

    def fetch(self, url: str, headers: object = None) -> Any:
        if not url.startswith(self._base + "/") or ".." in url:
            raise ValueError(f"Recurso bloqueado: {url}")
        return super().fetch(url, headers)


def fecha_larga(start: datetime.date, end: datetime.date | None = None) -> str:
    """Fecha larga del evento, con la misma lógica que el HTML original (`docs/07` §3)."""
    if end is None or start == end:
        return f"el {start.day} de {MESES[start.month - 1]} de {start.year}"
    if (start.year, start.month) == (end.year, end.month):
        return f"del {start.day} al {end.day} de {MESES[start.month - 1]} de {start.year}"
    if start.year == end.year:
        return (
            f"del {start.day} de {MESES[start.month - 1]} al "
            f"{end.day} de {MESES[end.month - 1]} de {start.year}"
        )
    return (
        f"del {start.day} de {MESES[start.month - 1]} de {start.year} al "
        f"{end.day} de {MESES[end.month - 1]} de {end.year}"
    )


def capitalizar(value: str) -> str:
    return value[:1].upper() + value[1:] if value else value


def _free_margin_px(document: weasyprint.document.Document) -> float:
    """Píxeles libres entre la última línea de texto del cuerpo y el pie.

    Se miden **líneas de texto**, no bloques: el `flex` de la hoja comprime los
    bloques y ocultaría el desborde (`docs/07` §7.5).
    """
    from weasyprint.formatting_structure import boxes

    boxes_list = list(document.pages[0]._page_box.descendants())
    footer = next(b for b in boxes_list if getattr(b, "element_tag", "") == "footer")
    main = next(b for b in boxes_list if getattr(b, "element_tag", "") == "main")
    last = max(
        (b.position_y + b.height for b in main.descendants() if isinstance(b, boxes.TextBox)),
        default=footer.position_y,
    )
    return float(footer.position_y - last)


def render(layout: str, context: dict[str, object], page: str = PAGE_LETTER) -> bytes:
    """Renderiza un layout EXPOINCO a PDF de una sola hoja.

    `layout` es el nombre del archivo dentro del directorio de layouts
    (`membrete.html.j2`, `invitacion.html.j2`).
    """
    base = Path(get_settings().templates_dir)
    environment = SandboxedEnvironment(
        loader=FileSystemLoader(str(base)), undefined=StrictUndefined, autoescape=True
    )
    environment.filters["capitalizar"] = capitalizar
    html = environment.get_template(layout).render(pagina=page, **context)

    document = weasyprint.HTML(
        string=html, base_url=base.as_uri() + "/", url_fetcher=SafeFetcher(base)
    ).render()
    free = _free_margin_px(document)
    if free < 0 or len(document.pages) != 1:
        raise DocumentOverflowError(
            f"El contenido excede la hoja en {-free:.0f} px (páginas: {len(document.pages)})"
        )
    return bytes(document.write_pdf())
