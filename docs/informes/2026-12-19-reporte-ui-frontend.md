# Reporte de interfaz (UI) — sitio público y paneles

**Fecha:** 19 de diciembre de 2026
**Alcance:** `frontend/src` completo — 2 hojas de estilo (`global.css` 6.024 líneas, `panel.css` 1.711), 40 componentes y el layout base.
**Método:** revisión estática del CSS y de los componentes (reglas responsive, capas, tablas, botones, desbordes, accesibilidad y menús). La validación visual en navegador sigue pendiente del entorno del propietario (`npm run build`, `docs/08` §9).

---

## 1. Resumen ejecutivo

La base de la interfaz es **sana y cuidada**: usa unidades fluidas, evita desbordes de texto, tiene trampa de foco en las ventanas flotantes y reglas responsive en los cortes importantes. No hay tablas HTML que se desalineen: las vistas «tabulares» son tarjetas y filas con rejilla que colapsan a una columna en móvil.

Se detectaron **10 hallazgos**: 2 afectan la legibilidad o el uso (deben corregirse), 4 afectan consistencia/accesibilidad y 4 son de mantenimiento. El más grave es de **contraste**: los filtros de Empresas y el tablero por etapa usan fondos claros con textos claros dentro de un panel oscuro, es decir, **texto casi invisible**.

| Gravedad | Hallazgos | Cuáles |
|---|---|---|
| **A — legibilidad / uso** | 2 | UI-01 contraste de filtros y tablero · UI-02 capas del chat frente a ventanas flotantes |
| **B — consistencia / accesibilidad** | 4 | UI-03 regla CSS duplicada en acciones · UI-04 movimiento reducido · UI-05 foco en el menú móvil · UI-06 cierre del menú del panel |
| **C — mantenimiento** | 4 | UI-07 colores literales · UI-08 escala de capas · UI-09 nombre de usuario en móvil · UI-10 botón de cierre flotante |

---

## 2. Hallazgos de gravedad A

### UI-01 · Bloques claros con texto claro dentro del panel oscuro (ilegible)

**Dónde:** `styles/panel.css` — `.panel-chips` (≈1352), `.panel-chips select` (≈1389),
`.panel-board-col` (≈1396), `.panel-board-col > button` (≈1414) y `.panel-board-col > button small`.
**En pantalla:** pestaña **Empresas** → filtros «Seguimiento, Ejecutivo, Rubro, País, Origen,
Contacto, No contactar» (`PanelApp.tsx:1444`) y la vista **Tablero por etapa** (`PanelApp.tsx:1456`).

**Qué pasa:** el panel está en tema oscuro (`.panel-shell` define `--p-text: #f4f0e7`
sobre `--p-bg: #10110f`), pero estos bloques fueron escritos con la paleta clara de
la maqueta de `docs/03`: fondos `#fdfbf6` y `#fff`. Los textos **heredan el color
claro del panel** y quedan con un contraste aproximado de **1:1** (crema sobre
blanco). Las etiquetas de los filtros, los valores de los desplegables y los
nombres de empresa del tablero no se leen. El detalle que lo delata: el
`<summary>` sí tiene color oscuro propio (`#25251f`), porque venía de la maqueta.

**Cómo corregirlo** (adaptar los bloques a las variables del panel):

```css
.panel-filters,
.panel-chips,
.panel-board-col {
    background: var(--p-surface);
    border-color: var(--p-line);
}

.panel-filters > summary,
.panel-chips label,
.panel-board-col h2 {
    color: var(--p-text);
}

.panel-chips select,
.panel-board-col > button {
    color: var(--p-text);
    background: var(--p-field);
    border-color: var(--p-line-strong);
}

.panel-board-col > button small,
.panel-board-col > p.panel-hint {
    color: var(--p-muted);
}

.panel-chips .btn-link { color: var(--yellow); }
```

---

### UI-02 · El botón del chat queda encima de las ventanas flotantes

**Dónde:** `styles/global.css` — `.chat-widget` (≈5505, `z-index: 1000`),
`.public-request-backdrop` (≈5476, `z-index: 1000`), `.stand-detail-backdrop` (≈3697,
`z-index: 1000`) y `.whatsapp-float-container` (≈4469, `z-index: 999`).

**Qué pasa:** el fondo del formulario público («Déjanos tus datos») y la ventana del
stand comparten nivel de capa con el chat flotante. Como el chat se dibuja después
en la página, queda **encima** de la ventana: en pantallas chicas su burbuja de
60 px puede tapar botones del formulario, y da la sensación de que la ventana no
es modal. Lo mismo puede ocurrir con el botón de WhatsApp.

**Cómo corregirlo:**

```css
.public-request-backdrop,
.stand-detail-backdrop {
    z-index: 1200;              /* siempre por encima de chat y WhatsApp */
}

/* Opcional: ocultar la burbuja mientras hay un formulario abierto */
body:has(.public-request-backdrop) .chat-fab,
body:has(.public-request-backdrop) .whatsapp-float-container {
    display: none;
}
```

---

## 3. Hallazgos de gravedad B

### UI-03 · Regla duplicada para las acciones de fila (botones de distinto tamaño)

**Dónde:** `styles/panel.css` ≈745 y ≈1455, ambas definen `.panel-row-actions`
(alrededor hay otra para `.panel-row-actions .btn`).

**Qué pasa:** la segunda definición cambia el `gap` (0,5rem → 0,35rem) y añade
`margin-left: auto`, y `.panel-row-actions .btn` reduce el relleno de los botones
(0,65/1,1rem → 0,3/0,6rem). Como las dos reglas se aplican a todas las filas de
acciones (empresas, ejecutivos, reservas, importaciones…), los botones tienen
tamaños distintos según la sección y el espaciado cambia dentro de la misma lista.
No rompe el diseño, pero se ve inconsistente y es un foco de errores futuros.

**Cómo corregirlo:** dejar **una sola** definición (la compacta, si se prefiere),
borrar la duplicada y, si se quiere el botón pequeño solo en la tabla de
paquetes, usar una clase específica (`.panel-drag-row .panel-row-actions .btn`).

### UI-04 · Las animaciones del panel no respetan «reducir movimiento»

**Dónde:** `styles/panel.css` (animaciones `panelFadeIn`, `panelModalIn`,
`panelBackdropIn`, `panelSheetIn`); `global.css:5442` sí contempla
`prefers-reduced-motion` para la web pública.

**Qué pasa:** un usuario con el sistema configurado para reducir movimiento sigue
viendo desplazamientos y escalamientos en cada apertura de sección o ventana.

**Cómo corregirlo:**

```css
@media (prefers-reduced-motion: reduce) {
    .panel-content > section,
    .panel-modal,
    .panel-modal-backdrop,
    .panel-nav.is-open,
    .panel-bell-menu {
        animation: none;
    }
}
```

### UI-05 · El menú móvil del sitio público no atrapa el foco

**Dónde:** `components/Header.astro` (script del cajón móvil).

**Qué pasa:** está muy bien construido (`aria-expanded`, `aria-hidden`, bloqueo de
scroll, cierre con Escape, clic en el fondo, clic en los enlaces y devolución del
foco al botón), pero al pulsar **Tab** repetidamente el foco sale del cajón y
recorre el contenido de detrás, que está oculto visualmente.

**Cómo corregirlo:** reutilizar la trampa de foco que ya existe para las ventanas
del panel (`PanelApp.tsx:122-160`): al abrir, guardar el elemento activo; dentro
del cajón, recorrer `a, button` y volver al primero al llegar al último; al
cerrar, restaurar el foco.

### UI-06 · El menú hamburguesa del panel no se cierra con Escape ni al pulsar fuera

**Dónde:** `components/PanelApp.tsx:1392` (`.panel-menu-toggle`) y `panel.css:1215`.

**Qué pasa:** el botón tiene `aria-label`, `aria-expanded` y `aria-controls`, y el
menú se cierra al elegir una sección — pero no con la tecla Escape ni al tocar el
contenido, que es lo que un usuario espera de un cajón móvil.

**Cómo corregirlo:** un efecto de unas líneas:

```tsx
useEffect(() => {
  if (!menuOpen) return;
  const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuOpen(false); };
  window.addEventListener('keydown', onKey);
  return () => window.removeEventListener('keydown', onKey);
}, [menuOpen]);
```

---

## 4. Hallazgos de gravedad C (mantenimiento)

| ID | Dónde | Qué pasa | Corrección |
|---|---|---|---|
| **UI-07** | `panel.css` (bloques de filtros y tablero) | Colores literales (`#fdfbf6`, `#fff`, `#e6e0d2`, `#25251f`, `#8a8375`) en vez de las variables `--p-*` del panel: es el origen del UI-01 | Sustituir por variables (ver UI-01) |
| **UI-08** | `global.css` | Capas sin escala común: 999, 1000, 9999, 100000, 999999 según el componente | Fijar una escala: cabecera 100 · desplegables 300 · fondos de ventana 1200 · cajón móvil 2000 · pantalla de bienvenida 3000 |
| **UI-09** | `panel.css:1345` | A 420px se ocultan el nombre del usuario y el rótulo de la marca sin alternativa | Mantener el nombre truncado con `title`, o moverlo a un menú de usuario |
| **UI-10** | `panel.css:987-1010` | El botón de cierre de las ventanas usa `float: right` con `clear: both` en los hermanos: funciona, pero es frágil si se reordena el contenido | Envolver cabecera del modal en flex y fijar el botón con `margin-left: auto` |

---

## 5. Lo que está bien hecho (verificado)

Para no cambiar lo que funciona, esto quedó comprobado y debe conservarse:

- **Sin desbordes:** `min-width: 0` en las columnas de rejilla y flex, y
  `overflow-wrap: anywhere` en nombres, correos y códigos largos. En la web,
  `html { overflow-x: clip; max-width: 100vw }` evita el scroll horizontal
  fantasma.
- **Sin tablas que se desalineen:** no hay elementos `<table>`. Las vistas de
  datos usan tarjetas (`.panel-list-row`), rejillas de 3 columnas que colapsan a 1
  a 760px y listas de pares `dt/dd` que pasan a una columna a 600px.
- **Ventanas flotantes:** trampa de foco completa, cierre con Escape pulsando el
  botón de cierre, bloqueo del scroll de fondo con `:has()`, contenido con
  `overflow-y: auto`, botón de cierre siempre visible (`position: sticky`) y
  pantalla completa en móvil con respeto por las áreas seguras
  (`env(safe-area-inset-*)`).
- **Tipografía fluida:** `clamp()` en títulos y cifras; nada de tamaños fijos que
  rompan en pantallas pequeñas.
- **Objetivos táctiles:** botones con `min-height: 2,6rem` (≈42px) y foco visible
  (`outline` de 3px en `:focus-visible`).
- **Responsive del panel con cuatro cortes:** 1100px (columna del menú más
  estrecha), 760px (el menú pasa a hamburguesa, listas a una columna, ventanas a
  pantalla completa), 600px (herramientas y acciones a media pantalla, indicadores
  a dos columnas) y 420px (pestañas a media pantalla, rótulos largos ocultos).
- **Panel del chat público:** `width: min(380px, 100vw - 32px)` y altura máxima
  relativa a `100dvh`; se adapta solo.
- **Base:** `<meta name="viewport">` correcto, `lang="es"`, contraste de la paleta
  oscura por encima de 7:1 en textos principales.

---

## 6. Cómo se comporta en cada ancho (referencia para la revisión visual)

| Ancho | Sitio público | Panel |
|---|---|---|
| 320–375 px | Menú en cajón, plano con scroll interno, formulario en pantalla completa | Menú en hamburguesa, listas a una columna, ventanas a pantalla completa, indicadores a 2 columnas |
| 480–760 px | Tarjetas apiladas, marquesina más lenta | Igual que 375 con más aire; la barra superior envuelve la búsqueda |
| 768–1024 px | Rejillas de 2 columnas | Menú lateral visible (13–15rem) y contenido fluido |
| ≥1200 px | Rejillas completas, plano con controles de zoom | Menú 15rem, listas con 3 columnas de datos |

---

## 7. Plan de corrección ordenado

1. **UI-01** (contraste de filtros y tablero) — es el único defecto que impide
   usar la pantalla; son ~20 líneas de CSS.
2. **UI-02** (capas: chat y ventanas) — 4 líneas.
3. **UI-03** (regla duplicada de acciones) — borrar 3 líneas y ajustar una.
4. **UI-04** (movimiento reducido) — 6 líneas.
5. **UI-06** (Escape en el menú del panel) — 6 líneas de React.
6. **UI-05** (foco en el cajón móvil) — reutilizar la lógica existente (~15 líneas).
7. **UI-07 a UI-10** — limpieza de mantenimiento, sin impacto visible.

**Correcciones 1–6:** tocan `styles/panel.css`, `styles/global.css`, un efecto en
`PanelApp.tsx` y el script de `Header.astro`; ninguna cambia reglas de negocio.

**Último paso recomendado:** con el build de Astro en el entorno del propietario,
abrir el sitio y el panel en el modo de dispositivos del navegador (320, 375,
768 y 1024 px) y comprobar las secciones: Empresas (filtros y tablero), Reservas,
Documentos (vista previa del PDF), el chat y el formulario público.

---

## 8. Correcciones aplicadas (19 de diciembre de 2026, `docs/13` §19)

| Hallazgo | Estado | Cómo se corrigió |
|---|---|---|
| UI-01 contraste de filtros y tablero | **Corregido** | `.panel-filters`, `.panel-chips`, `.panel-board-col` y sus controles pasados a las variables del panel (`--p-surface`, `--p-field`, `--p-text`, `--p-muted`): se eliminan los fondos `#fdfbf6`/`#fff` con texto claro heredado |
| UI-02 capas de chat y ventanas | **Corregido** | Fondos de ventanas (stand y formulario) a `z-index: 1200`, sobre chat (1000) y WhatsApp (900); con `body:has(.public-request-backdrop)` se ocultan los botones flotantes mientras hay un formulario abierto |
| UI-03 regla duplicada de acciones | **Corregido** | Una sola definición de `.panel-row-actions` (wrap + `margin-left: auto`); eliminada la segunda y el padding compacto de sus botones |
| UI-04 movimiento reducido | **Corregido** | Bloque `@media (prefers-reduced-motion: reduce)` en `panel.css` que desactiva animaciones y transiciones del panel |
| UI-05 foco en el cajón móvil | **Corregido** | Trampa de foco en `Header.astro`: Tab/Shift+Tab recorren solo los controles del cajón abierto |
| UI-06 cierre del menú del panel | **Corregido** | Efecto en `PanelApp.tsx`: Escape cierra el cajón del menú |
| UI-07 colores literales | **Corregido** | Sustituidos por variables `--p-*` (quedó resuelto junto con UI-01) |
| UI-08 escala de capas | **Corregido** | Escala documentada al inicio de `global.css` (100/900/1000/1200/1300/2000/2100/3000) y valores normalizados conservando el orden relativo |
| UI-09 usuario invisible a 420px | **Corregido** | El nombre se trunca (`max-width: 5.5rem`) en vez de ocultarse y se añade `title` en el DOM |
| UI-10 botón de cierre con `float` | **Corregido** | El botón ocupa línea propia con `margin-left: auto` (sticky); se elimina el `clear: both` de los hermanos, que dependía de enumerarlos |

**Verificación:** sintaxis de los dos CSS y de los componentes modificados sin
errores (esbuild). La validación visual en navegador (320/375/768/1024 px) sigue
siendo del entorno del propietario; se recomienda empezar por Empresas (filtros
y tablero) y por el formulario público con el chat abierto.
