# Reporte de Validación de Flujos

## Plataforma Comercial EMC — Expo El Alto 2027

**Fecha:** 8 de diciembre de 2026 · **Alcance:** validación funcional por rol + revisión de calidad de código
**Documentos de referencia:** `docs/03-especificacion-de-paneles.md`, `docs/05-flujos-por-rol.md`, `docs/06-flujos-de-automatizacion.md` (complementos: `docs/04` datos/API).

---

## Cómo leer este reporte

Este documento **cruza lo documentado en `docs/` contra lo realmente implementado en el código**, función por función, para cada rol. Cada pantalla/función se evalúa con esta estructura:

| Bloqué | Qué significa |
|---|---|
| **Debe tener (docs)** | Lo que exige la especificación (con referencia a la sección). |
| **Implementado (evidencia)** | Archivo + endpoint + servicio que lo respalda (traza componente → API → router → servicio). |
| **Falta** | Lo documentado ausente o parcial en el código. |
| **Errores detectados** | Bugs, permisos mal aplicados, endpoints sin consumir, contradicciones docs↔código. |
| **Detalle funcional** | Qué hace cada función, **qué envía** (payload/endpoint), **qué recibe**, **cómo** (método/validaciones/transacción), **a quién** (cliente/ejecutivo/sistema/n8n) y sus condiciones. |


**Leyenda:** ✅ implementado y funcional · ⚠️ parcial / con observaciones · ❌ ausente · 🐛 bug detectado.

---

## Resumen ejecutivo

El **esqueleto backend está sólido**: permisos centralizados, transacciones todo-o-nada, errores `problem+json`, migraciones coherentes, contratos n8n↔internal alineados y flujos de acceso completos. **Las brechas están mayoritariamente en la capa de UI** (acciones con backend listo pero sin botón/ventana) y en **dos automatizaciones pendientes** (`daily` y respaldos).

### Estado por rol

| Rol | Situación general |
|---|---|
| **Cliente (sitio público)** | ✅ Muy completo. Plano, selección, formulario validado, confirmación con constancia, WhatsApp y chat funcionales. |
| **Administrador** | ⚠️ Sólido en Envíos, Chat/FAQ, Configuración y backend de documentos/venta directa; faltan Reportes, partes de la ventana de empresa, plantillas (tema/versionado) y la acción «Cancelar venta» en UI. |
| **Ejecutivo** | ✅ Acceso y cartera sólidos; ⚠️ faltan «Mis reportes», «Registrar venta» completo, «No contactar», «Reservar para un cliente» desde el stand y el bloque «Hoy». |

### Top brechas consolidadas (prioridad alta → media)

1. **Reportes ausentes** (admin §3.11 y ejecutivo §4.5 «Mis reportes»): sin UI ni endpoints dedicados (reconocido como Fase 5).
2. **`daily` no implementado** (`POST /v1/internal/daily` → **501**, sin workflow n8n `daily`): las alertas «oportunidad/reserva sin actividad (>7 días)» y «respaldo antiguo» nunca se generan; «Respaldos» queda informativo. **AF-11 (respaldos) sin implementar** (sin `pg_dump`, subida cifrada a R2, retención ni prueba de restauración).
3. **Ventana de empresa sin sus 6 pestañas**: sin gestión de contactos (no hay endpoints), sin «No contactar» (API `do-not-contact` **sin consumir**), sin «Historial»/«Envíos»; «Reasignar» y «Contacté por WhatsApp» con API sin UI.
4. **«Registrar venta» incompleto** (ejecutivo §4.3 y venta directa admin §3.5.1): falta moneda obligatoria, selección de stands+paquete, edición del monto **con motivo**, y comprobante/contrato (requiere R2). Si un stand no está disponible, el error no indica cuál.
5. **Acciones con backend listo pero sin UI**: «Cancelar venta» (`/reservations/{id}/cancel`), «Marcar No contactar», «Contacté por WhatsApp» (`/first-contact`), «Crear stand», «Ajustar precio masivo» (`/stands/bulk-price`), «Reservar para un cliente» desde la ventana del stand, `assignment/redistribute`.
6. **Plantillas incompletas** (§3.6): faltan «Duplicar», «Archivar», «Restaurar versión», «Marcar predeterminada» y todo el **Tema y marca**; el editor es JSON crudo (sin bloques, «Insertar variable», validador ni interruptor «Bloqueado»); el envío de documentos **ignora el campo «Asunto»** de la plantilla.
7. **Perfiles y usuarios**: Configuración→Usuarios no puede crear **administradores** (solo `ejecutivo`); «Mi perfil» del admin se renderiza vacío; falta la **búsqueda global** del encabezado (§2).
8. **Calidad de código**: duplicación en la generación de código `EMC-{id:05d}` y sobre todo en la **normalización de teléfonos (4 reglas distintas)**, que puede hacer fallar la lista de exclusión; **`packages` e `imports` no escriben auditoría**; faltan notificaciones prometidas (ej. resolución de duplicados).

### Lo que está particularmente bien

- **Acceso completo** (§2): login único con rol determinado por API, cookie httpOnly rotativa + fallback de token de pestaña, bloqueo a los 5 intentos / 15 min, «olvidé contraseña» neutro, reset de un solo uso (30 min) que revoca sesiones, sin cambio obligatorio.
- **Flujos del cliente (AF-01)**: constancia + confirmación con PDF adjunto + aviso al ejecutivo, en una transacción con rollback y asignación por equidad.
- **`tick` (AF-02)** completo: expiración de bloqueos, alertas con dedup y horario laboral, reposición de reclamos a los 10 min, salud de automatización; **N1** idempotente con doble barrera de exclusión.
- **Despacho de correos (AF-03)** con tope diario, freno de cuenta (5 fallos duros → `pausada` + alerta al admin) y PDF limitado por `claim_token`.
- **Backend de documentos**: validación de descuento, cláusulas de contrato, aviso `document_overflow`, transacciones todo-o-nada.

---

## Índice

1. **Rol Cliente (sitio público)** — plano, selección, formulario, confirmación, WhatsApp, chat, bloqueo expirado.
2. **Rol Administrador (panel)** — §3.1 Inicio · §3.2 Empresas · §3.3 Plano e inventario · §3.4 Paquetes · §3.5 Reservas y ventas · §3.6 Plantillas · §3.7 Documentos · §3.8 Envíos · §3.9 Ejecutivos · §3.10 Chat y FAQ · §3.11 Reportes · §3.12 Configuración · §3.13 Auditoría.
3. **Rol Ejecutivo + Acceso + Automatización** — A) Acceso · B) Panel Ejecutivo · C) Automatización (n8n).
4. **Calidad de código** — flujo, huecos de cableado, duplicaciones, auditoría/notificaciones, contratos n8n.

---
---

# 1 · ROL CLIENTE — Sitio público

> Fuente: `docs/03` §1 · `docs/05` §1 · `docs/06` (AF-01, N1).

# Validación funcional — ROL CLIENTE (sitio público) · EMC Expo El Alto 2027

- **Repo:** `emc-producciones` (rutas relativas a ese repo)
- **Fecha de validación:** 2026-12-08
- **Fuentes de verdad:**
  - `docs/03-especificacion-de-paneles.md` §0 (reglas), §1.1–1.4 (sitio público), §2 (acceso público relevante)
  - `docs/05-flujos-por-rol.md` §1 (Cliente: 1.1 reservar stands, 1.2 botón WhatsApp, 1.3 chat, 1.4 bloqueo expirado), §4 (etapas), §5 (diagrama)
  - `docs/06-flujos-de-automatizacion.md` AF-01 (solicitud web), AF-02 (tick: expiración de bloqueo), AF-05 (constancia/documento), AF-06 (chat), AF-03 (envío de correo)
- **Código rastreado (evidencia = lectura directa de archivos):**
  - Frontend: `frontend/src/pages/index.astro`, `frontend/src/components/*` (InteractivePlano, PublicRequestModal, ChatWidget, StandMap, PackagesLive, Header, Hero, BrochureModal, ContactFooter, ImpactStats, ExpoArena, Expansion, AboutExpo, Sponsors, IntroPreloader), `frontend/src/lib/{publicState,planoGeometry,countdown,api,types,format,errors}.ts`
  - Backend: `backend/app/modules/{leads,stands,packages,settings,chat}/router.py` (`public_router`), `leads/service.py` (POST /requests), asignación, reservas/bloqueo, `core/{public_guard,scope}.py`
- **Método:** traza pantalla → componente → `api.ts` → router → servicio; cada afirmación citada con archivo y línea aproximada. Todo lo consignado proviene de código leído; lo no encontrado se declara explícitamente como «no encontrado».
- **Estado del informe:** ✅ completo (secciones verificadas una a una)

---

## Pantalla 1 — Plano interactivo y selección de stands

### Plano con 3 estados, filtros y ventana de stand
**Debe tener (docs):** `docs/03` §0 y §1.1: plano SVG existente con 3 estados públicos (Disponible/Reservado/Vendido), actualización cada 10–15 s; filtros por zona, tipo y «solo disponibles»; «Inhabilitado no se muestra»; ventana flotante del stand con código, zona, tipo, 9 m², precio, beneficios y estado; «Seleccionar» máx. 3 y deshabilitado si no está disponible; opción de compra por stand (básico o paquete Oro/Platino/Diamante aplicable al tipo, el paquete reemplaza el precio); bandeja de selección con total referencial (sin sumar paquete y stand); sección de paquetes desde API; «Continuar solicitud»; si un stand seleccionado cambia de estado: aviso «Este stand ya no está disponible» y se quita.

**Implementado (evidencia):**
- Plano: `frontend/src/pages/index.astro` monta `<InteractivePlano client:visible />` → `frontend/src/components/InteractivePlano.tsx` (321 líneas). SVG vía `ExpoArena.tsx` + coordenadas `frontend/src/lib/planoGeometry.ts` (`STAND_COORDS`, 52 slots).
- Datos: `InteractivePlano.tsx:37-40` llama `apiGet('/v1/public/stands')` y `apiGet('/v1/public/packages')` → `frontend/src/lib/api.ts:208` (`apiGet`→`apiFetch`) → `backend/app/modules/stands/router.py:224` (`@public_router.get("/stands")`, caché 5 s + ETag) → `stands/service.py:85 public_stands_data()` (solo `enabled=True`, sin datos de clientes).
- 3 estados públicos: `stands/service.py:63 public_status()` (un bloqueo vencido se publica Disponible) y `:74 public_display_status()` (bloqueo temporal → publicado **Reservado**), tal como exige `docs/03` §0. El frontend distingue `vendido` / `reservado` (todo lo ≠ disponible) / `disponible` (`InteractivePlano.tsx:52,116,265`).
- Actualización cada 15 s: `InteractivePlano.tsx:71` (`setInterval(update, 15_000)`), dentro del rango 10–15 s documentado.
- Filtros: estado `all|disponibles|reservados` (`InteractivePlano.tsx:26,157-180`), zona (`:27,181-186`) y tipo (`:28,187-192`); el atenuado aplica los 3 (`:217-221`).
- Stand deshabilitado no se publica: `public_stands_data` filtra `Stand.enabled.is_(True)` (`stands/service.py:41-44`).
- Detalle del stand: panel lateral `stand-info` (`InteractivePlano.tsx:257-316`) —no un modal— con código (`STAND {code}`), zona/ubicación + tipo (`:259`), estado (`:262-268`), superficie `m²` (`:270-273`), tarifa por m² (`:275-278`), inversión estimada (`:280-284`), «Opción por stand» con select «Stand con paquete básico» + paquetes aplicables (`:286-298`), «Incluye» = `stand.benefits` (`:300-305`), botón de selección (`:307-312`) y «Continuar solicitud (n)» (`:313-315`).
- Máximo 3: `frontend/src/lib/publicState.ts:12` (`MAX_SELECTION = 3`) y `addStand()` (`:56-71`, rechaza al llegar al tope); botón deshabilitado si `selectionCount >= 3` y el stand no está ya seleccionado (`InteractivePlano.tsx:307`); además el backend rechaza >`hold.max_stands` (`leads/service.py:367-374`, 422 `too_many_stands`) y el esquema limita `stands` a `max_length=3` (`leads/schemas.py:24`).
- Selección deshabilitada si no disponible: `disabled={currentStand.status !== 'disponible'}` (`InteractivePlano.tsx:307`).
- Opción de compra por stand: `packagesForStand()` filtra paquetes por `applies_to` (`publicState.ts:48-53`); `priceOf()` reemplaza el precio del stand por el del paquete, nunca suma (`publicState.ts:42-45`).
- Bandeja de selección: `selectionTotalsByCurrency()` (`publicState.ts:103-108`) y el resumen dentro del formulario (`PublicRequestModal.tsx:164-168`), con «Total referencial» por moneda. **Nota:** no hay bandeja independiente visible; el detalle elegido se muestra solo dentro del modal de solicitud (`removeStand()` existe en `publicState.ts:73` pero ningún componente lo invoca).
- Cambio de estado de un stand seleccionado: en cada refresco `dropIfUnavailable()` lo quita y se muestra el aviso «Este stand ya no está disponible y se quitó de su solicitud: …» (`InteractivePlano.tsx:57-63`, `publicState.ts:110-115`).
- Sección de paquetes: `PackagesLive.tsx` consulta `GET /v1/public/packages` (mismo `apiGet`): precios y beneficios desde API.

**Falta:**
- La ventana del stand es un panel lateral fijo (`.stand-info`), no la «ventana flotante (modal centrado / hoja a pantalla completa en móvil)» que exige `docs/03` §0.2 para selección de stand.
- Label del botón: «Agregar a la solicitud» / «Actualizar selección» en vez de «Seleccionar» (menor).
- No hay bandeja de selección visible independiente con opción de quitar items (solo resumen dentro del formulario).

**Errores detectados:**
- `frontend/src/lib/countdown.ts` **no existe** (la tarea lo listaba); la cuenta regresiva vive en `frontend/src/lib/format.ts:63 countdownTo()`.
- El mapa pinta `stand.id` como número visible (`InteractivePlano.tsx:236`) mientras el tooltip/panel usan `stand.code`; si `id` ≠ código puede confundir (menor).
- `slot` se deriva de `map_ref` con fallback al índice (`:45-49`): si la API no provee `map_ref` con sufijo 1–52, los stands se ubican por orden de id (riesgo de colisión de posición; no verificado en ejecución).

**Detalle funcional:**
- `Carga del plano` → hace: obtiene stands + paquetes y los refresca cada 15 s | envía: `GET /v1/public/stands`, `GET /v1/public/packages` (sin auth) | recibe: `{items:[{id,code,zone,location_label,type,area_m2,price,currency,map_ref,benefits,status}]}` | cómo: `apiGet` → `stands/router.py:224` (caché 5 s, ETag, `Cache-Control: public, max-age=5`) → `public_stands_data()` (solo `enabled`, 3 estados públicos) | a quién: cliente | condiciones: bloqueo vencido se publica Disponible de inmediato (`public_status`); bloqueo vigente se publica «Reservado».
- `Filtrar` → hace: atenúa stands fuera de estado/zona/tipo | envía: nada (client-side) | recibe: — | cómo: `isDimmed` (`InteractivePlano.tsx:217-221`) | a quién: cliente | condiciones: los filtros no alteran la selección.
- `Seleccionar stand` → hace: agrega a la bandeja (máx. 3) con opción de compra | envía: nada aún (estado local) | recibe: — | cómo: `addStand()` evita duplicados y respeta `MAX_SELECTION=3` | a quién: cliente | condiciones: deshabilitado si no está `disponible` o se alcanzó el máximo.
- `Elegir opción de compra` → hace: cambia paquete básico ↔ paquete | envía: nada aún | recibe: — | cómo: `packagesForStand` por `applies_to`; `setPurchaseOption` recalcula precio (paquete reemplaza stand) | a quién: cliente | condiciones: select deshabilitado si el stand no está disponible.
- `Continuar solicitud` → hace: abre el formulario único con el detalle elegido | envía: evento `emc:open-request-form` `{source:'plano'}` | recibe: — | cómo: `openRequestForm()` (`publicState.ts:127-129`) → `PublicRequestModal` | a quién: cliente | condiciones: deshabilitado con 0 stands.

---

## Pantalla 2 — Formulario flotante único

### Formulario de solicitud (empresa, correo, rubro, país, WhatsApp + Turnstile + honeypot)
**Debe tener (docs):** `docs/03` §1.2: se abre desde «Continuar solicitud», «Solicitar información» (encabezado escritorio/móvil), botón flotante de WhatsApp y chat; mantiene el detalle de stands y paquetes elegidos; campos: empresa 2–150, correo (formato, minúsculas), rubro (activos + «Otro»), país (Bolivia/Perú/Brasil/Argentina/Otro), WhatsApp E.164 (`phonenumbers`); Turnstile + honeypot; aviso con enlace al tratamiento de datos bajo el botón; «Enviar» → `POST /v1/public/requests`; errores: 409 «Uno de los stands ya no está disponible» (vuelve al plano), 429 «Demasiados intentos…», validación por campo. `docs/05` §1.1: en una transacción busca/crea empresa, crea contacto y lead, conserva ejecutivo propietario o asigna por equidad, bloquea stands; si alguno no está disponible revierte todo y responde 409. `docs/06` AF-01: idempotencia, normalización E.164, `price_snapshot`, `stand_events`, actividad/auditoría/notificación, constancia + correos, respuesta 201 con `wa.me`.

**Implementado (evidencia):**
- Componente: `frontend/src/components/PublicRequestModal.tsx` (186 líneas), montado global en `index.astro` (`<PublicRequestModal client:load />`); abre con el evento `emc:open-request-form` (`PublicRequestModal.tsx:48-56`) — mismo modal para las 4 entradas: plano (`InteractivePlano.tsx:313`), encabezado escritorio y drawer móvil (`Header.astro:118,138-139`), WhatsApp (`index.astro:70-71`), chat (`ChatWidget.tsx:54,169`).
- Detalle de stands elegidos: `PublicRequestModal.tsx:164-168` (lista `código · paquete · precio` + total referencial por moneda vía `selectionTotalsByCurrency`).
- Campos y validación cliente: empresa `minLength=2 maxLength=150 required` (`:170`); correo `type=email required` + `.toLowerCase()` (`:108,171`); rubro `select required` con opciones de `GET /v1/public/rubros` + «Otro» (`:62-66,172`) → backend `settings/router.py:163 public_rubros` (solo `Rubro.active`); país `select` con las 5 opciones (`:173`); WhatsApp `pattern="^\+[1-9][0-9]{7,14}$"` (`:174`); honeypot `web` oculto (`:175`); Turnstile se renderiza solo si `PUBLIC_TURNSTILE_SITE_KEY` (`:68-99,177`); aviso de datos con `PUBLIC_PRIVACY_URL` (`:176`); botón «Enviar» con estado «Enviando…» (`:179`).
- Envío: `PublicRequestModal.tsx:101-127` → `apiPost('/v1/public/requests', payload, {idempotencyKey: crypto.randomUUID()})` (`api.ts:210-211`; header `Idempotency-Key` en `api.ts:123`) → `backend/app/modules/leads/router.py:44-57` `POST /v1/public/requests` (201).
- Guardas del endpoint: `check_honeypot(payload.web)` (422 silencioso si se llena, `public_guard.py:48-51`), `check_rate_limit(ip, email)` 5 intentos / 10 min por IP y correo (`public_guard.py:24-25,54-67` → 429 `rate_limited`), `verify_turnstile` (403 `turnstile_required`/`turnstile_failed`; sin secreto en local no exige token, `public_guard.py:83-100`).
- Validación servidor (`leads/schemas.py:18-31`): empresa 2–150, `EmailStr`, rubro 1–80, país regex de las 5 opciones, whatsapp 8–30, `stands` máx. 3, `origin` `web|whatsapp|chat` (default `web`), `conversation_id`, `web`, `turnstile_token`.
- Normalización y creación (`leads/service.py:322-623` `create_web_request`):
  - Idempotencia: misma `Idempotency-Key` devuelve la respuesta almacenada (`:353-358`) y carrera de commit resuelta con `IntegrityError` → respuesta previa (`:606-619`); la respuesta se persiste en `IdempotencyKey` (`:597-604`).
  - WhatsApp a E.164 con `phonenumbers.parse/is_valid_number` (`:248-255`), correo a minúsculas (`:361`), razón social recortada (`:360`).
  - Límite de stands configurable `hold.max_stands` (default 3) → 422 `too_many_stands` (`:367-374`).
  - Busca empresa por señales fuertes (correo/teléfono/nombre normalizado) vía `find_duplicate_signals` (`:379-395`); si existe → la reutiliza y `notify_admins('solicitud_empresa_existente')` (`:396-404`); si es dudosa → `register_company_candidates` sin fusionar (`:426-428`).
  - Rubro: se valida/existe solo al crear empresa nueva (`:406-413`); «Otro» → sin rubro.
  - Contacto sin nombre, por correo de la empresa (`:430-445`).
  - Lead `EMC-xxxxx` (`create_lead`, `:67-116`): código `EMC-{id:05d}`, etapa `nuevo`, origen, `lead_items` con `price_snapshot` vía `ensure_lead_item` (`stands/service.py:366-396`) y bloqueo por stand en orden ascendente de id (`leads/service.py:101-107`).
  - Bloqueo atómico `hold_stand` (`stands/service.py:296-364`): `SELECT … FOR UPDATE` + `UPDATE` condicional (solo `disponible` o bloqueo vencido) con `.returning`; **0 filas → 409 `stand_not_available`**; si toma un bloqueo vencido registra la expiración del anterior, encola N1 y notifica al ejecutivo anterior (`:316-336`); escribe `stand_event` de bloqueo (`:356-361`). Todo o nada: la transacción la cierra `create_web_request` (`commit=False` en `create_lead`, commit único `:606-607`); si `hold_stand` lanza 409, no hay commit → rollback total.
  - Asignación: `assign_lead(db, lead, reason="auto", to_executive=company.owner_executive_id)` (`:483-486`) → `assignment/service.py:69-110`: conserva el ejecutivo propietario si existe; si no, elige por menor carga con desempate por lead más antiguo y `pg_advisory_xact_lock` (`:60-66`); si la empresa no tenía propietario queda a nombre del asignado (`:87-88`); sin candidatos → lead sin asignar + alerta crítica (`:104-109`). Registra `assignment_history` y auditoría (`:90-103`).
  - Actividad de sistema (`:493-503`) y notificación al ejecutivo `nuevo_lead_asignado` (`:504-509`).
  - Constancia + correos (ver Pantalla 3).
  - Respuesta 201 (`:571-595`): `code`, `lead_id`, `expires_at` (máx. de `hold_expires_at`), `executive{full_name, job_title, whatsapp_e164, public_email}`, `constancia_url` (firmada HMAC, solo con stands), `whatsapp_url` (`wa.me` con mensaje + código, `_whatsapp_link` `:626-634`), `stands[].{code,status}`.
  - Aviso a n8n: `outbound_service.notify_outbound_ready(db)` tras el commit (`:621-622`); los correos quedan `en_cola` para AF-03.

**Falta:**
- **`origin` nunca se envía desde el frontend**: el payload (`PublicRequestModal.tsx:106-115`) no incluye `origin` ni `conversation_id`, y el tipo `PublicRequestIn` (`types.ts:85-96`) ni siquiera los declara. El listener del evento ignora `event.detail.source` (`:49-53`). Consecuencia: todo lead entra como `web`, aunque venga del botón WhatsApp (`docs/05` §1.2) o del chat (AF-06), y la conversación del chat **nunca se vincula al lead** (AF-06 paso 5).
- En 409 el modal solo muestra el mensaje; `docs/03` §1.2 exige «vuelve al plano» y §1.1 exige quitar el stand ya no disponible (el plano lo hará en su próximo refresco de 15 s, pero el usuario queda en el modal con la selección intacta).
- Aviso de datos: solo se muestra si existe `PUBLIC_PRIVACY_URL` (`:176`); sin la variable no hay aviso ni enlace.

**Errores detectados:**
- **`constancia_url` relativa usada como `href` tal cual**: el backend devuelve `/v1/public/requests/{code}/constancia?token=…` (`leads/service.py:258-262`) y el frontend la usa directa (`PublicRequestModal.tsx:156`). `PUBLIC_API_URL` puede ser otro origen (`api.ts:15`) y `astro.config.mjs` **no define proxy** para `/v1`: el enlace se resuelve contra el origen del sitio y devolverá 404 salvo que se sirvan juntos. Debe pasarse por `apiUrl()` (`api.ts:18-20`).
- **Idempotency-Key efímera**: se genera un `crypto.randomUUID()` por clic (`:118`), por lo que un reintento tras un error de red no reutiliza la misma clave: puede crear leads duplicados si el primer POST llegó al servidor.
- Turnstile condicionado a configuración: si falta `PUBLIC_TURNSTILE_SITE_KEY` se envía sin token y el backend sin secreto lo acepta (`public_guard.py:4-5` lo admite para local; riesgo si en producción falta una de las dos variables).
- `rubro` no se valida cuando la empresa ya existe (`service.py:396-428` solo lo valida en la rama de creación): se acepta un valor arbitrario de rubro en ese caso (menor; 1–80 chars por esquema).
- El backend **no valida que el paquete sea aplicable al tipo del stand** (`service.py:454-458` solo comprueba que exista y esté `active`); la regla «paquete aplicable al tipo» vive solo en el frontend (`publicState.ts:48-53`).

**Detalle funcional:**
- `Abrir formulario` → hace: modal único con detalle de selección | envía: nada | recibe: selección desde `publicState` + rubros de `GET /v1/public/rubros` | cómo: evento `emc:open-request-form`; `apiGet('/v1/public/rubros')` (`PublicRequestModal.tsx:62`) → `settings/router.py:163` (solo rubros activos) | a quién: cliente | condiciones: si la API de rubros falla, el select queda solo con «Otro» (`:64`).
- `Enviar solicitud` → hace: registra empresa/contacto/lead/bloqueos y devuelve confirmación | envía: `POST /v1/public/requests` con `{empresa, correo, rubro, pais, whatsapp, web:'', turnstile_token?, stands:[{stand_id, package_id}]}` + header `Idempotency-Key` | recibe: 201 `{code:'EMC-xxxxx', lead_id, expires_at, executive{…}, constancia_url, whatsapp_url, stands[]}` o `application/problem+json` | cómo: honeypot → rate limit (5/10 min por IP y correo) → Turnstile → validación Pydantic → transacción única: duplicados → contacto → lead (`EMC-{id:05d}`, etapa `nuevo`) → `ensure_lead_item` (`price_snapshot`) → `hold_stand` condicional por stand en orden de id → `assign_lead` (propietario o equidad) → actividad/auditoría/notificación → constancia + `outbound_messages` (`constancia` al cliente, `interno` al ejecutivo) → commit → `outbound-ready` a n8n | a quién: cliente (respuesta), ejecutivo (notificación de panel + correo interno), n8n (webhook `outbound-ready`; AF-03 envía el correo de confirmación con constancia adjunta desde el correo de EMC) | condiciones: stand tomado por otro → 409 `conflict:stand_not_available` y **rollback total** (nada se guarda); 429 `rate_limited`; 422 `validation_error` por campo (`field='whatsapp'|'rubro'`, `reason='too_many_stands'|'unknown_stand'|'package_not_available'`); sin ejecutivos disponibles → lead sin asignar + alerta crítica al administrador.

---

## Pantalla 3 — Confirmación (ventana flotante)

### Confirmación de solicitud: código, cuenta regresiva, ejecutivo, constancia y WhatsApp
**Debe tener (docs):** `docs/03` §1.3: código de solicitud (EMC-00123) · cuenta regresiva (solo con stands) · datos del ejecutivo (nombre, cargo, WhatsApp, correo) · «Descargar constancia (PDF)» (solo con stands) · «Escribir a mi ejecutivo por WhatsApp» (`wa.me` con mensaje y código) · aviso «Esta solicitud está sujeta a validación y no constituye una venta confirmada.» Sin stands (botón de WhatsApp o chat): se abre WhatsApp automáticamente y queda «Abrir WhatsApp» como respaldo. `docs/05` §1.1: el bloqueo sigue aunque se cierre la página; la constancia se descarga con el código. `docs/06` AF-01 paso 9: constancia (`generado`, PDF bajo demanda) + correo de confirmación con constancia y aviso al ejecutivo por n8n.

**Implementado (evidencia):**
- Vista: `PublicRequestModal.tsx:137-160` (rama `result` del mismo modal): título «Solicitud registrada», «Referencia: **EMC-xxxxx**» (`result.code`, generado `EMC-{id:05d}` en `leads/service.py:99`); cuenta regresiva «El bloqueo vence en mm:ss (fecha)» solo si `result.expires_at` (`:141-147`), con tick de 1 s (`:41-46`) y `countdownTo()` (`format.ts:63-79`); bloque del ejecutivo con nombre + cargo + WhatsApp + correo (`:148-155`, campos `executive.{full_name,job_title,whatsapp_e164,public_email}` de `leads/service.py:583-589`); botón «Descargar constancia PDF» si `constancia_url` (`:156`); botón «Escribir por WhatsApp» si `whatsapp_url` (`:157`); aviso legal `docs/03` §1.3 literal (`:26,158`).
- Cuenta regresiva solo con stands: `expires_at` solo se llena con stands (`leads/service.py:575-582`, toma el `hold_expires_at` máximo); sin stands es `null` y el bloque no se renderiza.
- Constancia PDF (solo con stands): `constancia_url = signed_constancia_url(code)` (`leads/service.py:258-262`, HMAC-SHA256 del código con `signing_secret`, 32 hex) → `GET /v1/public/requests/{code}/constancia?token=…` (`leads/router.py:60-71`) → `validate_constancia_token` (comparación en tiempo constante, `service.py:265-269`) → `constancia_pdf_by_code` (`:637-654`, busca el `Document kind='constancia'` del lead) → `documents_service.render_pdf` (PDF bajo demanda; en local no se persiste en R2, AF-05).
- Creación de la constancia: `documents/service.py:151-191 create_constancia` — `status='generado'`, código propio, `data_snapshot` con empresa/contacto/ejecutivo/stands/bloqueo/leyenda legal del panel (`legal.texts.leyenda_constancia`, `docs/03` §3.12).
- WhatsApp: `whatsapp_url` = `https://wa.me/<número>?text=` con mensaje «Hola, le escribo por mi solicitud EMC-xxxxx (empresa) de la Expo …» (`leads/service.py:626-634`); el enlace del modal es `<a target="_blank">` (`PublicRequestModal.tsx:157`).
- Correos (AF-01 paso 9 / AF-03): con stands se encola al cliente el correo de confirmación `kind='constancia'` con `document_id` (adjunta el PDF) construido por `_correo_confirmacion` (`leads/service.py:278-319`, texto de `docs/03` §5.6: saludo, bloqueo N minutos, ejecutivo con WhatsApp/correo, aviso) y siempre (con y sin stands) el aviso interno al ejecutivo `kind='interno'` (`:549-569`). Idempotencia por `constancia:{lead.id}` y `aviso-ejecutivo:{lead.id}` (`:543,564`). Tras el commit se avisa a n8n con `outbound-ready` (`:621-622`) y AF-03 los envía desde el correo de EMC con `Reply-To` del ejecutivo.

**Falta:**
- **Apertura automática de WhatsApp sin stands**: `docs/03` §1.3 exige «se abre WhatsApp automáticamente y queda «Abrir WhatsApp» como respaldo»; el frontend solo muestra el enlace (`:157`), nunca abre `wa.me` automáticamente (ni con origen whatsapp).
- No hay «Abrir WhatsApp» como acción de respaldo diferenciada tras un intento fallido de apertura automática (solo el botón normal).

**Errores detectados:**
- **Enlace de constancia con URL relativa** (repetido de Pantalla 2): `href={result.constancia_url}` (`PublicRequestModal.tsx:156`) apunta a `/v1/public/...` relativo al origen del sitio; sin proxy en `astro.config.mjs`, la descarga rota si API y sitio están en orígenes distintos. Debe usar `apiUrl()`.
- **Token de constancia sin expiración ni nonce**: el token HMAC depende solo del código (`service.py:258-269`); nunca vence y es el mismo siempre. Cualquiera con el enlace descarga la constancia a perpetuidad (los documentos internos de `docs/04` §6.1 hablan de «enlaces firmados» que se limpian en `daily` — AF-02 «Limpieza: … enlaces firmados» — pero este enlace no tiene vencimiento que limpiar).
- Si no hay ejecutivo asignado (sin candidatos), el bloque del ejecutivo desaparece silenciosamente (`:148` condicionado a `full_name`) y `whatsapp_url` es `null` (`_whatsapp_link` sin perfil): la confirmación queda sin canal de contacto visible, sin aviso de que un ejecutivo se asignará después (contradice §1.3 «datos del ejecutivo»).
- Cuenta regresiva vencida: `countdownTo` devuelve `00:00` y el modal no informa que el bloqueo expiró ni la consecuencia («ya no está garantizado»), solo la fecha (`format.ts:74`).

**Detalle funcional:**
- `Cuenta regresiva` → hace: muestra mm:ss hasta `expires_at` | envía: nada | recibe: `expires_at` (ISO) del POST | cómo: `countdownTo` con tick de 1 s | a quién: cliente | condiciones: solo con stands; al llegar a 0 muestra `00:00` sin más aviso.
- `Descargar constancia` → hace: descarga el PDF de la solicitud | envía: `GET /v1/public/requests/{code}/constancia?token=…` (sin auth) | recibe: `application/pdf` (`Content-Disposition: attachment`) | cómo: token HMAC validado con `hmac.compare_digest`; PDF renderizado bajo demanda (`render_pdf`) desde el `data_snapshot` | a quién: cliente | condiciones: solo con stands; token incorrecto o lead/documento inexistente → 404 `not_found`; anónimo y sin expiración.
- `Escribir por WhatsApp` → hace: abre `wa.me` con mensaje y código | envía: nada (enlace) | recibe: — | cómo: URL construida en el backend con el WhatsApp del ejecutivo (`_whatsapp_link`) | a quién: ejecutivo (canal directo del cliente) | condiciones: `null` si el ejecutivo no tiene WhatsApp en su perfil.
- `Correo de confirmación` → hace: confirma la solicitud al cliente con constancia adjunta y avisa al ejecutivo | envía: `outbound_messages` (`kind='constancia'` con `document_id` al cliente; `kind='interno'` al ejecutivo) + webhook `outbound-ready` | recibe: acuse de n8n en `POST /v1/internal/outbound/{id}/result` | cómo: transacción de AF-01; `en_cola, scheduled_at=now()`; AF-03 reclama con `claim`, adjunta el PDF de `GET /v1/internal/documents/{id}/pdf` y reintenta 5/15/45 min | a quién: cliente + ejecutivo (vía n8n/SMTP de EMC) | condiciones: solo con stands hay correo al cliente; sin contacto con correo no se encola (`:527`); n8n caído → mensajes quedan `en_cola`; fallo definitivo → `fallido` + aviso al ejecutivo (`envio_fallido`).

---

## Pantalla 4 — Chat flotante

### Chat con sugerencias, «Dejar mis datos» y «Nueva conversación»
**Debe tener (docs):** `docs/03` §1.4: burbuja que abre/minimiza; bienvenida (asistente virtual); caja de texto máx. 500 caracteres; sugerencias rápidas («Precios», «Paquetes», «Ver plano», «Hablar con un ejecutivo»); «Dejar mis datos» (abre el formulario flotante); «Nueva conversación»; aviso «Respuestas automáticas; la información final la confirma un ejecutivo». `docs/05` §1.3: responde desde FAQ; sin coincidencia responde la IA con información aprobada; sin IA respuesta fija + «Dejar mis datos»; el envío sigue 1.1/1.2 y vincula el chat al lead; si pide una persona, se redirige al WhatsApp de su ejecutivo. `docs/06` AF-06: `POST /v1/public/chat`, rate limit 20/IP/10 min, sesión anónima, FAQ (texto completo español) antes que LLM, herramientas (`buscar_faq`, `info_evento`, `listar_stands_disponibles`, `ver_paquetes`, `abrir_formulario`), validación `{respuesta, intencion, accion_ui}`, guardado de `conversations`/`chat_messages`, y prohibiciones al agente (no crear leads ni bloquear stands).

**Implementado (evidencia):**
- Widget: `frontend/src/components/ChatWidget.tsx` (213 líneas), montado en `index.astro` (`<ChatWidget client:load />`). Burbuja `chat-fab` que abre/minimiza (`:202-210`); bienvenida del asistente (`:18-19,64`); caja `textarea maxLength=500` (`:178-191`, `text.maxChars=500`); sugerencias «Precios, Paquetes, Ver plano, Hablar con un ejecutivo» (`:65-70`) que se reemplazan por `reply.sugerencias` si llegan (`:108`); «Dejar mis datos» → `openRequestForm({source:'chat'})` (`:169-171`); «Nueva conversación» → nuevo `session_id` (UUID) en `sessionStorage` y reinicio del transcript (`:81-93`); aviso «Respuestas automáticas…» (`:24,197`); estado de error con mensajes traducidos (`:110-121`).
- Envío: `POST /v1/public/chat` con `{session_id, message}` (`:103-106`, recortada a 500) → `backend/app/modules/chat/router.py:24-30` → `chat/service.py:99-165 handle_message`.
- Backend AF-06:
  - Rate limit configurable (`chat.config.limites`, default 20 mensajes / 10 min por IP; `public_guard.py:26-27,70-79` → 429 `rate_limited`, traducido en el widget).
  - Tope de caracteres del config (`max_caracteres` default 500, duro 2000 en `schemas.py:26,55-59`) → 422 `message_too_long`.
  - Sesión anónima: `Conversation` por `session_id` (`_open_conversation`, `:167`), mensajes persistidos (`:137-158`).
  - Anti-inyección: `is_injection_attempt` → respuesta fija `GUARD_REPLY` con `accion_ui='abrir_formulario'`, sin consultar al modelo (`:113-116`, `chat/guard.py`).
  - FAQ primero: `faq_service.best_answer` (búsqueda de texto completo en español) → `intencion='faq'` sin LLM (`:117-122`).
  - IA: `config.habilitado` → `_ask_agent` con `llm_router` (historia de 6 turnos, prompt de sistema con herramientas ejecutadas, validación `{respuesta,intencion,accion_ui}`; reintento y luego mensaje fijo si la salida no valida, `:185-226`); si está deshabilitada → `config.mensaje_sin_ia` + `accion_ui='abrir_formulario'` (`:123-130`), exactamente el modo «sin IA» de AF-06.
  - Derivación: `accion_ui ∈ {abrir_formulario, hablar_ejecutivo}` marca la conversación `derivada` (`:46,160-162`); respuesta `ChatOut{respuesta,intencion,accion_ui,conversation_id,derivada,sugerencias}` (`schemas.py:44-55`, sugerencias por defecto = las 4 documentadas).
  - Prohibiciones al agente y herramientas: `chat/tools.py` (126 líneas) con `buscar_faq`, `info_evento`, `listar_stands_disponibles`, `ver_paquetes`, `abrir_formulario`; el agente no crea leads ni bloquea stands (AF-06).
- Acciones de UI del chat: `applyAction` (`ChatWidget.tsx:52-59`): `abrir_formulario`/`hablar_ejecutivo` → abre el formulario único; `ver_plano` → scroll a `#plano` (existe, `InteractivePlano`); `ver_paquetes` → scroll a `#paquetes` (existe, `PackagesLive.tsx:18`).

**Falta:**
- **Vinculación chat → lead nunca ocurre**: AF-06 paso 5 y `docs/05` §1.3 exigen que la solicitud enviada desde el chat vincule la conversación al lead. El backend lo soporta (`leads/service.py:473-481`, `conversation_id` en `PublicRequest`), pero `PublicRequestModal` no envía `conversation_id` y `ChatWidget` no expone el `conversation_id` que devuelve el chat (se descarta en `:103-107`). El código backend queda sin consumir.
- **«Si pide una persona, se redirige al WhatsApp de su ejecutivo»** (`docs/05` §1.3): `hablar_ejecutivo` abre el formulario corto, no `wa.me`. (Parcialmente justificable: el visitante aún no tiene ejecutivo asignado; la divergencia docs↔código debe resolverse en uno de los dos lados.)

**Errores detectados:**
- **Import roto de tipos**: `ChatWidget.tsx:15` importa `ChatAction` y `ChatReplyOut` de `../lib/types`, pero **`types.ts` no define ni exporta esos tipos** (grep en `frontend/src/lib/types.ts`: sin coincidencias). `tsc`/`astro check` fallarían; en runtime Vite/esbuild borra los tipos y funciona, pero el contrato de la respuesta del chat no está tipado.
- `sugerencias` del backend siempre devuelve las 4 por defecto (`ChatOut.sugerencias`), así que la línea `reply.sugerencias?.length ? … : suggestions` (`:108`) nunca varía: no hay sugerencias contextuales como sugiere la §3.10 (menor).
- El mensaje se trunca a 500 en cliente (`:105`) sin avisar al usuario si escribió más (el `maxLength` lo impide en la práctica).

**Detalle funcional:**
- `Enviar mensaje` → hace: responde al visitante (FAQ o IA) y persiste la conversación | envía: `POST /v1/public/chat` `{session_id, message}` | recibe: `{respuesta, intencion, accion_ui, conversation_id, derivada, sugerencias}` | cómo: rate limit por IP (20/10min) → guard de inyección → FAQ (texto completo) → LLM (herramientas + validación de esquema, reintento 1) o mensaje fijo si IA deshabilitada → guarda `ChatMessage` ×2 y actualiza `Conversation` | a quién: cliente (respuesta); administrador (conversaciones en «Chat y FAQ») | condiciones: 429 si excede el límite; 422 si >`max_caracteres`; sin coincidencia FAQ ni IA → mensaje fijo + `accion_ui='abrir_formulario'`; el agente nunca crea leads ni bloquea stands.
- `Dejar mis datos` → hace: abre el formulario flotante único | envía: evento `emc:open-request-form` `{source:'chat'}` | recibe: — | cómo: `openRequestForm` (`ChatWidget.tsx:169`) | a quién: cliente | condiciones: el envío sigue AF-01 (pero sin `origin`/`conversation_id`, ver Pantalla 2).
- `Nueva conversación` → hace: nueva sesión anónima | envía: nada | recibe: — | cómo: nuevo UUID en `sessionStorage` (`:35-49,81-93`) | a quién: cliente | condiciones: el historial anterior queda en `conversations` sin vincular.

---

## Pantalla 5 — Botón flotante de WhatsApp

### «Solicitar información» (botón flotante WhatsApp)
**Debe tener (docs):** `docs/03` §1.2 (el formulario se abre desde el botón flotante de WhatsApp); `docs/05` §1.2: el usuario completa el mismo formulario corto; el sistema detecta duplicados (si la empresa ya tiene ejecutivo, deriva a él y avisa al administrador) o asigna por equidad; lead → **Nuevo**; avisa al ejecutivo y abre `wa.me` con su número, texto y código de referencia; el ejecutivo continúa por WhatsApp y presiona «Contacté por WhatsApp».

**Implementado (evidencia):**
- Botón: `index.astro:50-67` (`.whatsapp-float`, tooltip «¿Consultas? Escríbenos») con script que despacha `emc:open-request-form` `{source:'whatsapp'}` (`:70-72`); el modal (`PublicRequestModal`) es el mismo formulario corto de Pantalla 2, con el detalle de stands elegidos si los hay.
- Duplicados y asignación: mismos servicios de AF-01 — `find_duplicate_signals` + `notify_admins('solicitud_empresa_existente')` (`leads/service.py:379-404`, «avisa al administrador» ✓) y `assign_lead` con conservación de propietario/equidad (`:483-486`); lead creado en etapa `nuevo` (`create_lead`, `:92`).
- Aviso al ejecutivo: notificación de panel `nuevo_lead_asignado` (`:504-509`) + correo interno `Nueva solicitud web {code}` (`:549-569`).
- `wa.me` con número, texto y código: `whatsapp_url` (`_whatsapp_link`, `:626-634`) se muestra como botón «Escribir por WhatsApp» en la confirmación (`PublicRequestModal.tsx:157`).

**Falta:**
- **Apertura automática de `wa.me` tras el envío** (§1.2 «…y abre `wa.me` con su número…» y §1.3 «se abre WhatsApp automáticamente»): solo se muestra el enlace; no hay `window.open`/redirect automático para este origen.
- **`origin='whatsapp'` nunca se envía** (ver Pantalla 2): el lead queda como `web`, contraviniendo `docs/04` §1.3 y AF-01 (origen `web|whatsapp|chat`) y perdiendo la trazabilidad del canal.
- «Contacté por WhatsApp»: acción del panel del ejecutivo (`docs/05` §1.2 paso 4); existe como primer contacto en el panel (`leads/router.py:118-129 POST /leads/{id}/first-contact` → `_first_contact`, `leads/service.py:146-157`); sin etiqueta literal «Contacté por WhatsApp» (menor; fuera del sitio público).

**Errores detectados:**
- Ninguno adicional a los ya anotados en Pantalla 2 (`origin`, `constancia_url`, idempotencia efímera).

**Detalle funcional:**
- `Botón WhatsApp` → hace: abre el formulario corto | envía: evento `emc:open-request-form` `{source:'whatsapp'}` (luego el POST estándar) | recibe: confirmación estándar | cómo: `index.astro:70-72` → `PublicRequestModal` → `POST /v1/public/requests` | a quién: cliente, ejecutivo, administrador, n8n | condiciones: idéntico a AF-01; sin stands la respuesta trae `expires_at=null` y `constancia_url=null`, y solo aviso al ejecutivo (sin correo al cliente).
- `Abrir wa.me` → hace: contacto directo con el ejecutivo | envía: nada (enlace) | recibe: — | cómo: `whatsapp_url` del backend (mensaje con código `EMC-xxxxx`) | a quién: ejecutivo | condiciones: manual (clic del usuario), no automático como exige la doc.

---

## Pantalla 6 — Bloqueo expirado (§1.4) y caducidad de la reserva temporal

### Bloqueo expirado
**Debe tener (docs):** `docs/05` §1.4: (1) el stand supera `hold_expires_at` y se muestra Disponible **de inmediato**; (2) en la siguiente ejecución de `tick` se persiste Disponible, se escribe el evento, se encola el correo N1 y se avisa al ejecutivo; (3) el ejecutivo decide si recontacta y el lead sigue abierto. AF-02: `tick` cada 5 min, `FOR UPDATE SKIP LOCKED`, motivo `expiracion`, N1 solo con plantilla publicada + correo + no exclusión; si el stand ya pasó a Reservado no hace nada; alerta «Stand por expirar» a los 20 min, una sola vez por bloqueo.

**Implementado (evidencia):**
- (1) Lectura inmediata: `stands/service.py:63-72 public_status()` convierte `bloqueado_temporal` vencido en `disponible` en **toda** lectura pública (`public_display_status`, `public_stands_data`), sin depender de n8n — comentado explícitamente en `internal/router.py:120-125`. El plano del sitio lo muestra Disponible en el próximo refresco (≤15 s).
- (2) Persistencia en `tick`: `internal/router.py:120-128` `POST /v1/internal/tick` → `stands/service.py:561-593 release_expired_holds()`: `SELECT … WHERE status='bloqueado_temporal' AND hold_expires_at <= now() ORDER BY id FOR UPDATE SKIP LOCKED`; por cada stand: `write_stand_event(…, to='disponible', reason=REASON_EXPIRACION)` (evento `stand_events` + `audit_log`, `:122-154`), limpia `hold_expires_at`/`held_by_lead_id`, `enqueue_n1` y `_notify_executive('bloqueo_expirado')` con dedup `hold-expired:{lead}:{stand}`.
- N1: `enqueue_n1` (`stands/service.py:164-220`): idempotencia `N1:{lead}:{stand}`, requiere contacto con correo, no estar en `SuppressionList`, y plantilla `nutricion` **activa/publicada** con versión (Fase 3); renderiza con `templating.render_string` (`_render_n1`, `:222-263`) y encola `OutboundMessage kind='nutricion'`, `en_cola`, `scheduled_at=now()` → AF-03 lo envía.
- (3) El lead no cambia de etapa en la expiración (`release_expired_holds` solo toca el stand): sigue abierto, tal como exige §1.4.
- Toma de un bloqueo vencido por otro cliente (`docs/02` §3): `hold_stand` (`stands/service.py:316-336`) persiste la expiración del titular anterior, encola su N1 y notifica antes de tomar el stand — coherente con AF-01 paso 7.
- Alerta «Stand por expirar» (20 min, una vez por bloqueo): `internal/router.py:185-205 _alert_expiring_holds` → `holds_expiring` (`stands/service.py:270-293`) con dedup `bloqueo_por_expirar:{lead}:{stand}` al ejecutivo (y regla documentada de aviso al administrador en AF-02).

**Falta:**
- Nada funcional esencial para el rol cliente; la vista pública no informa explícitamente al visitante de que su bloqueo venció (solo la cuenta regresiva llega a `00:00`, ver Pantalla 3).

**Errores detectados:**
- `enqueue_n1` comprueba `SuppressionList` pero no el flag `do_not_contact` del contacto; AF-02 exige «no esté en exclusión». El control existe aguas abajo en el reclamo de AF-03 (los mensajes que no pasan quedan `omitido`/`cancelado`), por lo que el efecto final es correcto pero el mensaje queda en cola en lugar de no encolarse (menor).
- AF-02 menciona aviso «al ejecutivo y al administrador» para «Stand por expirar»; `_alert_expiring_holds` notifica solo al ejecutivo del lead (`internal/router.py:195-203`; puede estar complementado en otro punto no leído — se deja constancia de lo leído).

**Detalle funcional:**
- `Expiración visible` → hace: el stand vencido se publica Disponible | envía: nada | recibe: — | cómo: `public_status()` al calcular cada lectura pública | a quién: cliente/visitante | condiciones: solo si `status='bloqueado_temporal'` y `hold_expires_at <= now()`.
- `tick / liberar bloqueos` → hace: persiste Disponible, registra evento, encola N1 y avisa | envía: n8n llama `POST /v1/internal/tick` (cada 5 min) | recibe: conteo `{released, …}` | cómo: `release_expired_holds` con `FOR UPDATE SKIP LOCKED`, evento `expiracion`, N1 idempotente, notificación dedup | a quién: sistema → ejecutivo (notificación + N1 al cliente vía n8n) | condiciones: si el stand ya está `reservado` no hace nada (el WHERE lo excluye); sin plantilla N1 publicada o sin correo no se encola; el lead permanece abierto.

---

## Resumen final — Top brechas del rol cliente

1. **`origin` y `conversation_id` nunca se envían desde el sitio** (`PublicRequestModal.tsx:106-115`; `types.ts:85-96` sin los campos): todo lead entra como `web`, el canal WhatsApp/chat pierde trazabilidad y la vinculación chat→lead de AF-06 paso 5 es código muerto. **Alto.**
2. **Enlace de constancia roto con API en otro origen** (`PublicRequestModal.tsx:156` usa la URL relativa del backend sin `apiUrl()`; sin proxy en Astro). **Alto.**
3. **`origin`/detalle no derivan en la UX exigida**: en 409 no se vuelve al plano, y tras enviar sin stands no se abre `wa.me` automáticamente (§1.2/§1.3). **Medio.**
4. **Tipos inexistentes `ChatAction`/`ChatReplyOut`** importados por `ChatWidget.tsx:15` (no están en `types.ts`): rompe la verificación de tipos del frontend. **Medio.**
5. **Panel del stand no es ventana flotante** (§0.2) y no hay bandeja de selección independiente con quitar items (§1.1). **Medio-bajo.**
6. **Idempotency-Key efímera por clic** (riesgo de leads duplicados en reintento) y **token de constancia sin expiración**. **Medio-bajo.**
7. **Backend no valida que el paquete sea aplicable al tipo del stand** en `POST /requests` (solo el frontend filtra `applies_to`). **Medio-bajo.**

**Lo que sí está completo y trazado de punta a punta:** plano con 3 estados públicos + filtros zona/tipo/disponibles + auto-refresh 15 s + aviso/remoción de stands perdidos; selección máx. 3 con opción de compra (paquete reemplaza precio); formulario único con las 5 validaciones + Turnstile + honeypot + rate limit; `POST /v1/public/requests` con transacción todo-o-nada, 409 por stand tomado (rollback total), idempotencia servidor, búsqueda de duplicados, conservación del ejecutivo propietario o asignación por equidad con candado, `price_snapshot`, `stand_events`, constancia + correos y webhook a n8n; confirmación con código `EMC-xxxxx`, cuenta regresiva, ejecutivo, constancia PDF firmada y `wa.me`; chat con FAQ→IA→modo fijo, guard de inyección, sesión anónima y «Dejar mis datos»; expiración de bloqueos visible de inmediato y persistida por `tick` con N1 y avisos.


---
---

# 2 · ROL ADMINISTRADOR — Panel

> Fuente: `docs/03` §3 · `docs/05` §3 · `docs/06`.

# Validación funcional — ROL ADMINISTRADOR · Panel EMC Expo El Alto 2027

**Alcance:** sección §3 completa de `docs/03-especificacion-de-paneles.md` (3.1–3.13), reglas §0 y estructura §2, flujos del administrador §3 de `docs/05-flujos-por-rol.md` y las automatizaciones que dispara el admin en `docs/06-flujos-de-automatizacion.md`.
**Método:** trazado componente → API → router → servicio → modelo sobre el código del repo. Todas las citas son rutas del repo con línea aproximada. Lo no encontrado se declara explícitamente como ausente.

---

## Reglas de interfaz (§0) y estructura común (§2)

**Debe tener (docs):** responsive; ventanas flotantes (modales) para empresa/stand/documento/formulario; listas compactas (5–6 columnas, filtros en chips, paginación por cursor); plano SVG interactivo con zoom y desplazamiento; errores de negocio con mensaje claro y acción sugerida; acciones destructivas con confirmación y motivo; pestaña «Historial» (`audit_log`) en cada ventana de detalle. Estructura común: barra superior con logo, **búsqueda global** por empresa/contacto/código, campana de notificaciones y menú de usuario; menú lateral colapsable con hamburguesa en móvil. Acceso único por correo y contraseña, sin selector de rol, con recuperación/restablecimiento de contraseña.

**Implementado (evidencia):**
- Ventanas flotantes: `frontend/src/components/PanelApp.tsx` usa `panel-modal-backdrop`/`panel-modal` para stand (l.~900), paquete (l.~933), oportunidad (l.~941), ejecutivo (l.~963), empresa (l.~988), reserva (l.~1024) y los formularios de nueva empresa/ejecutivo/venta directa (l.1052–1100). `DocumentsPanel.tsx`, `ChatFaqPanel.tsx` también usan modales.
- Errores con mensaje y acción sugerida: `frontend/src/lib/errors.ts` (`translateProblem`, tabla `MESSAGES`/`REASON_MESSAGES`, l.1–321) traduce cada `problem+json` del backend (`app/core/errors.py`).
- Confirmación en acciones destructivas: `window.confirm` en desactivar stand (`PanelApp.tsx` l.~207), desactivar paquete (l.~245), cambiar estado de stand (l.~408), bloquear/desactivar ejecutivo (l.~377), restablecer contraseña (l.~393), cancelar envío (`OutboundPanel.tsx` l.~112), quitar exclusión (l.~131), fusionar duplicados (`DuplicatesPanel.tsx` l.~27), anular documento (`DocumentsPanel.tsx` l.~233).
- Campana de notificaciones: `NotificationsBell.tsx` completo (contador de sin leer, `GET /v1/{admin,exec}/notifications`, `POST .../notifications/{id}/read`, refresco cada 60 s, l.52–75).
- Paginación por cursor: `frontend/src/lib/api.ts` `fetchAllPages` (l.262–278) sobre `{items,next_cursor}`; backend `app/core/pagination.py` (límite por defecto 50).
- Menú lateral colapsable/hamburguesa: `PanelApp.tsx` l.705–721 (`panel-menu-toggle`, `panel-nav`).
- Acceso/restablecimiento: login `PanelApp.tsx` `login` (l.138) → `POST /v1/auth/login`; «¿Olvidó su contraseña?» (l.~570) → `POST /v1/auth/password/forgot` (mensaje neutro, `app/modules/auth/router.py` l.141); reset con token de un solo uso → `POST /v1/auth/password/reset` (l.151) con formulario dedicado (PanelApp l.~505). Restauración de sesión por cookie httpOnly + token en sessionStorage (`api.ts` `restoreSession`, l.241–270).

**Falta:**
- **Búsqueda global** por empresa, contacto o código en la barra superior (§2): no existe; el topbar solo tiene marca, campana, nombre y «Salir» (`PanelApp.tsx` l.701–713).
- **Zoom y desplazamiento** del plano en el panel: `StandMap.tsx` dibuja el SVG plano sin controles de zoom/pan (§0.5 exige zoom y desplazamiento también en paneles).
- **Pestaña «Historial» (`audit_log`) en cada ventana de detalle** (§0.7): ninguna ventana (empresa, stand, reserva, documento) muestra su historial. El backend sí expone `GET /v1/admin/stands/{id}/events` (`app/modules/stands/router.py` l.152) pero no se consume.
- Listas compactas de 5–6 columnas: las listas del panel son «filas/tarjetas» con 2–3 datos visibles; varias columnas documentadas no se muestran (ver cada sección).
- Filtros en **chips colapsables**: solo existen selects simples (p. ej. filtro de etapa en Empresas, `PanelApp.tsx` l.~737).

**Errores detectados:**
- El menú del administrador incluye **«Mi perfil»** (`TAB_LABELS` l.35 y array de navegación l.717), pero su contenido solo se renderiza para `ejecutivo` (`PanelApp.tsx` l.833: `tab === 'perfil' && user.role === 'ejecutivo'`): el admin que hace clic queda con la pantalla vacía.
- El menú admin real (`PanelApp.tsx` l.717) es: Inicio · Empresas · **Importar** · **Duplicados** · Plano e inventario · Paquetes · **Oportunidades** · Reservas y ventas · Ejecutivos · Plantillas · Documentos · Envíos · Chat y FAQ · Configuración · Auditoría · Mi perfil. Difiere del menú documentado (§3): le **falta Reportes** y agrega Importar/Duplicados/Oportunidades como secciones de primer nivel (los docs dicen que Duplicados es **pestaña dentro de Empresas** y que Importar es un asistente flotante, no una sección).

**Detalle funcional:**
- `Login` → hace: autentica al usuario y abre el panel según rol | envía: `POST /v1/auth/login` `{email,password}` | recibe: `TokenResponse` (access_token + user) | cómo: token en memoria/sessionStorage, refresh por cookie httpOnly (`api.ts` l.100–115) | a quién: API de auth | condiciones: sin selector de rol; el backend determina el rol.
- `Campana` → hace: lista notificaciones y marca leídas | envía: `GET /v1/{admin,exec}/notifications`, `POST .../notifications/{id}/read` | recibe: `{items:[NotificationItem]}` | cómo: clic marca leída y navega a «inicio» (o «envíos» si es `alerta_sistema`), `NotificationsBell.tsx` l.91–103 | a quién: API | condiciones: nunca rompe el panel si falla (error silencioso + reintento).
- `Recuperar contraseña` → hace: envía enlace neutro y restablece con token | envía: `POST /v1/auth/password/forgot` `{email}`; `POST /v1/auth/password/reset` `{token,new_password}` | recibe: 202 / UserOut | cómo: mensaje neutro «Si ese correo está registrado…»; token de un solo uso (30 min) que revoca sesiones | a quién: API auth (correo saliente por n8n en backend) | condiciones: confirmación de contraseñas coincide en cliente.

---

### 3.1 Inicio

**Debe tener (docs):** Tarjetas: ocupación por estado sobre 52, avance de meta (reservado + vendido), ventas y anticipos. Embudo de seguimiento, leads nuevos sin primer contacto, carga por ejecutivo, ocupación por zona y tipo. Filtro de fechas y «Exportar resumen» (CSV). Alertas (lista con contador; clic abre el recurso): stand por expirar, lead sin primer contacto, oportunidad o reserva sin actividad, duplicados pendientes, sistema (n8n detenido, cuenta de envío con error, proveedor de IA agotado, respaldo antiguo).

**Implementado (evidencia):**
- Tarjetas admin (`PanelApp.tsx` l.793–810): Ocupación `vendidos+reservados/total` (l.795), Disponibles, Reservados, Vendidos, Ventas y Anticipos (suma por moneda de reservas `vendido`, `formatReservationTotals` l.678), Leads sin contactar, **Avance de meta** `summary.occupancy.goal` (l.805) — esta tarjeta se agregó en el cierre de Fase 2 (docs §3 «Cierre de brechas»).
- Embudo (admin): `PanelApp.tsx` l.831, conteo client-side por etapa.
- Alertas comerciales (client-side): leads sin primer contacto (l.815), acciones de seguimiento vencidas (l.816), stands por expirar (≤10 min restantes, l.676/817); clic abre la ventana del lead o del stand ✓.
- Alertas del sistema: `PanelApp.tsx` l.822–828 desde `summary.alerts.items` (`GET /v1/admin/dashboard`, `loadPanel` l.107) que a su vez son `notifications` generadas por `tick` → `_check_automation_health` (`app/modules/internal/router.py` l.155–169; `app/modules/internal/service.py` `automation_health` l.53–105: latido de n8n, cola atrasada, cuentas de envío, proveedores de IA).
- Backend completo para lo demás: `GET /v1/admin/dashboard` (`app/modules/dashboard/router.py` l.21, soporta `since`/`until`) devuelve `occupancy` con **by_status, by_zone, by_type, goal** (`dashboard/service.py` `occupancy` l.43–104), `sales` (l.107–121), `funnel` (l.124), `leads_without_first_contact` (l.133), **`load_by_executive`** (l.139–168) y `alerts` con contador (l.197–212).

**Falta:**
- **Carga por ejecutivo** y **ocupación por zona y tipo**: el backend las calcula (`dashboard/service.py` l.43–168) pero el Inicio **no las renderiza** (solo usa `occupancy.goal` y `alerts.items`).
- **Filtro de fechas** y **«Exportar resumen» (CSV)**: inexistentes en la UI (el endpoint acepta `since`/`until`, `dashboard/router.py` l.24–25, sin consumir).
- Alerta **«oportunidad o reserva sin actividad»** y **«respaldo antiguo»**: provienen de `POST /v1/internal/daily` (AF-02) que está **sin implementar** (`app/modules/internal/router.py` l.183: `status_code=_NOT_IMPLEMENTED`, devuelve `{"detail":"not_implemented"}`); por tanto nunca llegan al panel.
- Alerta **«duplicados pendientes»**: no se genera como notificación (la cola existe en `GET /v1/admin/duplicates?status=pendiente`, pero Inicio no la muestra).
- Contador visible de alertas en la lista (los docs piden «lista con contador»): solo la campana tiene contador.

**Errores detectados:**
- Umbral de «stand por expirar» inconsistente: el panel marca ≤10 min restantes (`PanelApp.tsx` l.676) mientras que el sistema genera la alerta con 20 minutos transcurridos (`internal/router.py` `_alert_expiring_holds`, l.172–198, `EXPIRING_ALERT_MINUTES`=20). Con bloqueo de 30 min son equivalentes, pero si se cambia `hold.minutes` divergen.
- El clic en las **alertas del sistema** abre la pestaña «Configuración» (`PanelApp.tsx` l.825), no el recurso afectado (los docs exigen «clic abre la empresa o el recurso»).
- Ocupación calculada sobre `stands.length` cargado y no sobre los 52 stands documentados (aceptable si el inventario es exactamente el cargado, pero difiere del texto).

**Detalle funcional:**
- `Tarjeta Ocupación` → hace: muestra vendidos+reservados sobre el total | envía: nada (usa `GET /v1/admin/stands` ya cargado) | recibe: lista de stands | cómo: cálculo client-side (l.673–677) | a quién: — | condiciones: el bloqueo vencido se cuenta como disponible vía `public_status` del backend.
- `Avance de meta` → hace: compara ocupación con la meta | envía: `GET /v1/admin/dashboard` | recibe: `occupancy.occupied` y `occupancy.goal` (meta = `Event.goals.ocupacion`, `dashboard/service.py` l.90–97) | cómo: `occupied = reservado+bloqueado+vendido` | a quién: — | condiciones: «Sin meta» si no hay `goals.ocupacion` (se configura en §3.12 Evento).
- `Embudo` → hace: cuenta oportunidades por etapa | envía: nada (client-side sobre `GET /v1/admin/leads`) | recibe: leads | cómo: 8 etapas fijas (l.831) | a quién: — | condiciones: el backend ofrece `funnel` en dashboard y no se usa.
- `Alertas del sistema` → hace: lista notificaciones de sistema con fecha | envía: nada | recibe: `dashboard.alerts.items` | cómo: slice(0,8), clic → pestaña Configuración | a quién: — | condiciones: se generan solo si `tick` corrió (n8n); con n8n detenido, el propio latido genera la alerta en el siguiente tick.

---

### 3.2 Empresas

**Debe tener (docs):**
- Lista con columnas Empresa · Rubro · Ejecutivo · Seguimiento · Última actividad · Contacto (✓/—). Filtros en chips: seguimiento (10 etapas), ejecutivo, rubro, país, origen, con/sin contacto, no contactar. **Vista lista y vista tablero** por etapa. Botones: «Nueva empresa», «Importar» (asistente flotante), «Invitar» (selección), «Exportar» (CSV), masivas («Reasignar», «Marcar No contactar»). Pestaña «Duplicados» (cola de pares).
- Ventana flotante con pestañas **Resumen** (datos editables incl. redes, ejecutivo, «No contactar» con motivo; contactos: agregar, editar, principal, correo inválido), **Seguimiento** (oportunidades con stands/opción/precio/descuento, línea de tiempo, «Registrar actividad», «Cambiar etapa» —Descartado exige motivo—, «Reasignar», «Contacté por WhatsApp», «WhatsApp», «Llamar», «Correo»), **Stands** («Reservar stand», «Registrar venta», «Liberar stand»), **Documentos** (lista + «Generar documento»), **Envíos** (invitaciones/correos y estado), **Historial** (auditoría).
- **Importar** en 4 pasos (plantilla CSV y carga .csv ≤5 MB con 9 columnas; «Asignar a» equitativo o un ejecutivo; vista previa con válidas/error/duplicados + «Descargar errores»; confirmar y ver resumen). `.xlsx` y mapeo de columnas NO deben presentarse como disponibles.
- **Duplicados:** comparación lado a lado con «Vincular al existente», «Mantener como distintas», «Fusionar» (confirma) y «Dejar en revisión».

**Implementado (evidencia):**
- Lista (`PanelApp.tsx` l.723–757): checkbox de selección múltiple, nombre + país/ciudad + seguimiento + marca «No contactar». Filtro por **seguimiento** (select con las 10 etapas, l.737) — el backend también filtra por `seguimiento` en `GET /v1/admin/companies` (`companies/router.py` l.71–90).
- Botones: «Agregar empresa» (modal `creatingCompany`, l.1052–1077), «Importar» (→ `ImportCompaniesPanel`), «Revisar duplicados» (admin), «Exportar CSV» (`exportCompanies` l.691–698: columnas empresa, país, ciudad, seguimiento, origen, no_contactar), «Invitar seleccionadas» (l.732–737 → `POST /v1/admin/companies/invite`), «Reasignar a + Reasignar seleccionadas» (l.738–742 → `POST /v1/admin/companies/bulk-reassign`, `companies/router.py` l.165–190, auditado `empresa_reasignada`).
- Ventana de empresa (`PanelApp.tsx` l.988–1023): resumen (seguimiento/origen/ejecutivo), botones «Invitar» (l.991) y «Generar documento» (l.1000: fija `wizardCompany`, abre Documentos), formulario editable: razón social, país, departamento, ciudad, rubro, NIT, sitio web (`saveCompany` l.268 → `PATCH /v1/admin/companies/{id}`).
- Importar (`ImportCompaniesPanel.tsx`, 99 líneas): descarga de plantilla (`GET /v1/admin/imports/template`, `imports/router.py` l.57), parseo CSV en cliente, `POST /v1/admin/imports` (preview), «Asignar a» equitativo o ejecutivo, resumen `total/ok/duplicates/errors`, «Descargar errores» (CSV generado en cliente), `POST /v1/admin/imports/{id}/confirm` (`imports/router.py` l.84). Límite 5 MB verificado en cliente (l.53). Solo `.csv` («accept=".csv"» l.77) — el `.xlsx` no se ofrece ✓.
- Duplicados (`DuplicatesPanel.tsx`, 42 líneas): cola `GET /v1/admin/duplicates?status=pendiente`; 4 acciones → `POST /v1/admin/duplicates/{id}/resolve` (`duplicates/router.py` l.48–86): `vincular`→estado `vinculado`, `distinto`→`distinto`, `fusionar`→`_merge_companies` (mueve contactos/leads/actividades a la empresa A, marca B `descartada`, l.88–105) con confirmación, `revision`→devuelve sin cambios (con `prompt` de motivo en cliente).
- Gestión de contactos (solo lectura): `GET /v1/admin/companies/{id}/contacts` (`companies/router.py` l.122–133) se usa en el paso 1 del asistente de documentos (`DocumentsPanel.tsx` l.126–132).

**Falta:**
- **Columnas** Rubro, Ejecutivo, Última actividad y Contacto (✓/—) en la lista (el dato existe en `Company`/`company_out` pero no se muestra; ni siquiera se muestra el nombre del ejecutivo, solo su id en la ventana).
- **Filtros** por ejecutivo, rubro, país, origen, con/sin contacto y no contactar (el backend solo soporta `seguimiento` como query; el resto no existe ni en API).
- **Vista tablero** por etapa (ausente; reconocido como pendiente en docs §4.6).
- **Acción masiva «Marcar No contactar»** (ausente en UI; reconocido en §4.6). El endpoint existe por empresa: `POST /v1/admin/companies/{id}/do-not-contact` (`companies/router.py` l.105–120) pero **no se invoca desde ningún componente**.
- **Ventana de empresa con pestañas** (Resumen/Seguimiento/Stands/Documentos/Envíos/Historial): la ventana es un único formulario plano. En particular faltan: **redes sociales** (`CompanyPatch.social` existe, `companies/schemas.py` l.43), **asignar ejecutivo** (`owner_executive_id` en `CompanyPatch` l.44, sin UI), **«No contactar» con motivo** (endpoint existe, sin UI), **contactos** (agregar/editar/marcar principal/marcar correo inválido — **no hay endpoints POST/PATCH de contactos en todo el backend**; `email_valid` solo existe como columna, `companies/models.py` l.88), **Seguimiento** (oportunidades con stands/opción/precio/descuento, línea de tiempo de actividades, «Reasignar» → `POST /v1/admin/leads/{id}/reassign` existe (`leads/router.py` l.177–198) sin consumir, «Contacté por WhatsApp» → `POST /v1/admin/leads/{id}/first-contact` existe (l.118–130) sin consumir, atajos WhatsApp/Llamar/Correo), **pestaña Stands** («Reservar stand», «Registrar venta», «Liberar stand» sobre la empresa), **pestaña Envíos** (historial de correos de la empresa), **pestaña Historial**.
- **Importar en 4 pasos**: es una sola pantalla; falta el paso 4 «ver resumen» tras confirmar (el preview simplemente se cierra, `ImportCompaniesPanel.tsx` l.71).
- **«Vista previa con posibles duplicados» diferenciada**: la vista previa marca `result` por fila (ok/duplicado/error) pero no agrupa ni resalta los duplicados como par.

**Errores detectados:**
- «Dejar en revisión» **no se audita**: `duplicates/router.py` l.58–59 devuelve el candidato sin `audit_service.record` cuando `action == "revision"` (los docs §0.7/§3.5 exigen auditoría en las decisiones). Tampoco se **avisa al ejecutivo** tras resolver (docs/05 §3.5: «aplica, audita y avisa al ejecutivo»); no hay `notify_user` en `resolve`.
- La comparación «lado a lado» de duplicados es solo `company_a ↔ company_b` con score y `JSON.stringify(row.signals)` crudo (`DuplicatesPanel.tsx` l.35) — JSON técnico al usuario, contra la regla §0.6 («nunca errores técnicos al público/usuario»).
- `bulk-reassign` audita una sola fila `entity="bulk"` (`companies/router.py` l.182–187) y **no valida que el ejecutivo destino esté activo** (a diferencia de `leads/reassign` que sí valida, `leads/router.py` l.184–188).
- El filtrado por seguimiento se aplica **sobre la página cargada en cliente** (l.757) aunque el backend soporta el query param; con más de 40 páginas (tope de `fetchAllPages`) el filtrado sería incompleto.

**Detalle funcional:**
- `Nueva empresa` → hace: crea empresa con contacto opcional | envía: `POST /v1/admin/companies` `{legal_name,country,department,city,rubro_id,contact:{full_name,position,email,whatsapp_e164,is_primary}}` | recibe: `Company` + `duplicate_candidates` (el UI **no muestra** los duplicados detectados) | cómo: validación de campos (longitudes), auditoría `empresa_creada`/candidatos de duplicado vía `duplicates_service.register_company_candidates` (`companies/service.py` l.63–83) | a quién: API | condiciones: `origin="carga_admin"`; el admin queda sin propietario salvo que lo asigne (campo no expuesto).
- `Invitar (selección o empresa)` → hace: encola invitaciones de texto plano | envía: `POST /v1/admin/companies/invite` `{company_ids:[...]}` | recibe: `{invitadas, omitidas:[{company_id,motivo}]}` | cómo: solo **elegibles** (`outbound/invitations.py` `ineligibility_reason` l.82–124: estado `prospecto`, con correo válido, `do_not_contact=false`, fuera de `suppression_list`, sin oportunidad/actividad/invitación previa), plantilla «Invitación» publicada, lote/ventana según `invitations.sending` (`_schedule_window` l.160), `idempotency_key=invitacion:{empresa}` (l.190) | a quién: cola `outbound_messages` → n8n (AF-03/AF-04) | condiciones: al confirmarse el envío la empresa pasa a seguimiento «invitada» (`companies.invited_at`); el panel muestra «Invitaciones en cola: N · omitidas: …» (`PanelApp.tsx` l.190).
- `Reasignar seleccionadas` → hace: cambia el propietario de empresas | envía: `POST /v1/admin/companies/bulk-reassign` `{company_ids,executive_id}` | recibe: `{reassigned}` | cómo: confirmación no exigida; auditoría `empresa_reasignada` | a quién: API | condiciones: solo admin (router l.165); no valida estado del ejecutivo destino.
- `Exportar CSV` → hace: descarga empresas visibles | envía: nada (generación client-side, l.691–698) | recibe: — | cómo: BOM UTF-8, comillas escapadas | a quién: navegador | condiciones: solo las empresas cargadas en memoria (40 páginas máx.).
- `Importar CSV` → hace: carga de empresas con vista previa | envía: `POST /v1/admin/imports` `{filename, rows[]}` y `POST /v1/admin/imports/{id}/confirm` `{owner_executive_id}` | recibe: `ImportOut {id,total,ok,duplicates,errors,rows[{row_number,result,detail}]}` | cómo: parseo CSV propio en cliente; encabezados exigidos `legal_name,country` (l.42–46); duplicados detectados contra la base y dentro del archivo (`imports/service.py` l.50–106); sin ningún dato de contacto → `contact_status=sin_contacto` (AF-08) | a quién: API; la confirmación crea empresas+contactos y reparte por equidad o al elegido | condiciones: `.xlsx` y mapeo de columnas no disponibles (correcto); ≤5 MB; errores descargables como CSV.
- `Resolver duplicado` → hace: vincular/mantener/fusionar/dejar en revisión | envía: `POST /v1/admin/duplicates/{id}/resolve` `{action, reason}` | recibe: `duplicate_out` | cómo: fusión mueve contactos, leads y actividades a A y marca B `descartada` (conserva auditoría); confirmación para fusionar | a quién: API | condiciones: `409 already_processed` si ya se resolvió; «revision» no cambia estado ni audita (bug).

---

### 3.3 Plano e inventario

**Debe tener (docs):** Plano interactivo con todos los estados de paneles y ventana flotante del stand (Código, zona, ubicación visible, tipo, área, precio, **beneficios básicos**, **estado y cuenta regresiva**, **empresa y ejecutivo**, «Editar», «Cambiar estado» con estados permitidos de 04 §2 y motivo\*, «Inhabilitar/Habilitar», «Historial»). Lista de stands (código, zona, tipo, precio, estado, empresa) con filtros por zona, tipo y estado. «Crear stand» (código\*, zona\*, ubicación visible, tipo\*, área\* (9), precio por m²\*, `map_ref`\*, notas). «Ajustar precio masivo» sobre una selección con vista previa (confirma). Todo cambio se refleja en el sitio público.

**Implementado (evidencia):**
- Plano interactivo del panel: `StandMap.tsx` (53 líneas) sobre `ExpoArena` + `planoGeometry.STAND_COORDS`; 4 clases de estado (disponible, reservado/bloqueado, vendido, inhabilitado) con leyenda; clic/teclado abre la ventana del stand (`onSelect`). El plano público (`InteractivePlano.tsx`, 321 líneas) sí tiene filtros de zona/tipo/estado y refresco cada 15 s, pero es de **sitio público**, no del panel.
- Grid de stands bajo el plano: código + estado (`PanelApp.tsx` l.851–859).
- Ventana del stand (`PanelApp.tsx` l.900–928): datos (estado, área, precio por m², zona, ubicación) + formulario admin «Editar» (`saveStand` l.202 → `PATCH /v1/admin/stands/{id}`, campos: code, zone_id, type, area_m2, price_per_m2, currency, map_ref, location_label, notes, enabled) + «Cambiar estado» (`changeStandStatus` l.403 → `POST /v1/admin/stands/{id}/transition` con `to_status` y `reason*` obligatorio, confirmación `window.confirm` l.408).
- Inhabilitar: checkbox `enabled` en el formulario con confirmación al deshabilitar (l.207); backend `disable_stand` exige que no haya reserva activa (`stands/service.py` l.572–583, `409 has_active_reservation`) y audita `stand_disabled`.
- Endbacks disponibles sin consumir: `POST /v1/admin/stands` (**crear stand**, `stands/router.py` l.83–107, con validación de código único `stand_code_exists`), `GET /v1/admin/stands/{id}/events` (**historial**, l.152–164), `POST /v1/admin/stands/bulk-price` (**precio masivo**, l.166–188), CRUD de zonas (l.40–70).
- Regla de estados en backend: `TRANSITIONS` (`stands/service.py` l.44–53) implementa `04` §2 (incluye `vendido → disponible` solo admin) y `manual_transition` (l.587–632) con motivo y `stand_events`+`audit_log` (`write_stand_event` l.118–141).

**Falta:**
- **«Crear stand»**: sin botón ni formulario en el panel (endpoint existe).
- **«Ajustar precio masivo»**: sin UI (endpoint existe, aunque su semántica difiere — ver errores).
- **Lista de stands** con columnas zona/tipo/precio/estado/empresa y **filtros por zona, tipo y estado**: solo hay un grid de código+estado, sin filtros.
- En la ventana del stand: **cuenta regresiva** del bloqueo (`hold_expires_at` está en el modelo `Stand` y `stand_out`), **empresa y ejecutivo** del lead titular (`held_by_lead_id`/reserva), **beneficios básicos** (config `stand.basic_benefits`), **precio total** (solo muestra precio/m²), **«Historial»** (endpoint existe), botón dedicado **«Inhabilitar/Habilitar»** (solo checkbox dentro del formulario de edición), y mostrar el **nombre de la zona** (muestra `zone_id` crudo, l.907).
- Zoom/desplazamiento del plano (regla §0.5).

**Errores detectados:**
- **El selector «Cambiar estado» ofrece opciones que el backend rechaza**: el formulario ofrece `disponible/reservado/vendido` (`PanelApp.tsx` l.921), pero `manual_transition` (`stands/service.py` l.587–632) solo admite transiciones **hacia `disponible`**; cualquier otro destino responde `422 invalid_transition` con `reason="use_specific_endpoint"` (traducido en `errors.ts` l.301–303 como «Este cambio debe hacerse desde la acción específica. Usa "Confirmar venta", "Liberar stand" o "Cancelar venta"» — acción que **no existe** en la UI). Elegir «Reservado» o «Vendido» siempre falla.
- `POST /v1/admin/stands/bulk-price` **no registra auditoría** (`stands/router.py` l.166–188, sin `audit_service.record`), no hace **vista previa** ni trabaja sobre una selección (filtra por `zone_id`/`type` y pisa `price_per_m2` de golpe). Contradice §3.3 («sobre una selección, con vista previa (confirma)») y §0.7/AF-05 («todo queda registrado»).
- La ventana del stand no distingue «Bloqueado temporal» con **cuenta regresiva** (§0 tabla de estados exige «ámbar, con cuenta regresiva» en paneles); solo muestra el texto del estado.

**Detalle funcional:**
- `Editar stand` → hace: actualiza datos del inventario | envía: `PATCH /v1/admin/stands/{id}` con 10 campos | recibe: `Stand` actualizado | cómo: validaciones de longitud/tipo del form; `enabled=false` dispara `disable_stand` (409 si hay reserva activa) | a quién: API | condiciones: el sitio público se actualiza solo (lecturas desde `GET /v1/public/stands` con caché de 5 s, `stands/router.py` l.217–245).
- `Cambiar estado` → hace: transición administrativa con motivo | envía: `POST /v1/admin/stands/{id}/transition` `{to_status, reason}` | recibe: `Stand` | cómo: confirmación en cliente; backend valida contra `TRANSITIONS`, escribe `stand_events` y `audit_log` (`stand_{to_status}`) | a quién: API | condiciones: **solo funciona `to_status="disponible"`** (liberar bloqueo/cancelar reserva o venta; si había reserva la pone `cancelado` y el lead a `descartado` o la etapa indicada por `lead_stage`, que el UI no envía); `motivo*` obligatorio en el form.
- `Inhabilitar` → hace: deshabilita el stand (desaparece del sitio público) | envía: `PATCH` con `enabled:false` | recibe: `Stand` | cómo: confirmación «¿Inhabilitar el stand X?»; backend audita `stand_disabled` | a quién: API | condiciones: rechazado con `has_active_reservation` si tiene reserva/venda activa; «Habilitar» es volver a marcar el checkbox.

---

### 3.4 Paquetes

**Debe tener (docs):** Lista (nombre, precio, descripción, aplica a, activo) y ventana de edición: nombre\*, descripción, precio\* (reemplaza el del stand), beneficios\* (viñetas ordenables), aplica a\* (interior/exterior/ambos), activo\*, orden. Botones «Crear», «Editar», «Activar/Desactivar», «Reordenar». Un paquete con ventas se desactiva, no se elimina. Cambios reflejados en el sitio.

**Implementado (evidencia):**
- Lista (`PanelApp.tsx` l.861–869): nombre, precio+moneda, activo/inactivo, `applies_to`.
- Ventana de edición (l.933–952, `savePackage` l.239–266 → `PATCH /v1/admin/packages/{id}`): nombre, descripción, precio, moneda, beneficios (textarea uno por línea), aplica a, orden (`sort_order`), activo (checkbox con confirmación al desactivar, l.245).
- Backend completo: `GET/POST/PATCH/DELETE /v1/admin/packages` (`packages/router.py` l.27–77). El `DELETE` implementa la regla «con ventas se desactiva, no se elimina»… en realidad **rechaza** la eliminación con `409 company_has_sales` cuyo mensaje sugiere «Desactívalo en lugar de eliminarlo» (`errors.ts` l.110). Precio: un paquete reemplaza el precio del stand (`pricing/service.py` `list_price` l.41–46) ✓ y valida `applies_to` (`package_applies` l.37).

**Falta:**
- **«Crear» paquete** (sin botón; `POST /v1/admin/packages` existe y no se consume).
- **«Reordenar»** como acción (solo el campo numérico `sort_order` dentro del formulario de edición; sin drag/reordenar).
- **Beneficios como viñetas ordenables**: es un textarea de líneas; el orden depende del orden de escritura.
- Descripción en la lista (se muestra solo al editar).
- **«Marcar como predeterminada»/eliminar** — los docs no piden eliminar; el endpoint `DELETE` existe **sin consumir** (endpoint huérfano).

**Errores detectados:**
- Ninguno funcional grave. Observación: la semántica del DELETE backend (error 409 en vez de «desactivar automáticamente») es coherente con el texto del error pero no con la frase literal de los docs («se desactiva, no se elimina»): el sistema **no** desactiva solo, exige que el admin lo haga manualmente.

**Detalle funcional:**
- `Editar paquete` → hace: modifica precio/beneficios/alcance/orden/estado | envía: `PATCH /v1/admin/packages/{id}` `{name,description,price,currency,benefits[],applies_to,active,sort_order}` | recibe: `Package` | cómo: confirmación al desactivar; validación de números mínimos en el form | a quién: API | condiciones: el sitio público lee `GET /v1/public/packages` (solo activos, orden por `sort_order`, `packages/router.py` l.83–104); un paquete inactivo no se ofrece al público ni en los selectores del panel (filtros `item.active`).

---

### 3.5 Reservas y ventas (+ 3.5.1 Venta directa)

**Debe tener (docs):** Lista: código, empresa, stand, paquete, estado, monto, ejecutivo. Ventana flotante: datos, comprobante y contrato, historial; «Confirmar venta», «Liberar stand» (motivo; lead a Descartado **o etapa anterior**), «**Cancelar venta**» (solo administrador; motivo\*), «Exportar» (CSV), «Registrar venta directa».
**Venta directa (solo admin):** Empresa (existente **o nueva** con razón social\*/rubro\*/país\* y aviso de duplicados), Contacto, Stand(s) disponibles con opción de compra\*, ejecutivo que cerró\*, monto total **calculado (04 §1.8) editable con motivo**\*, anticipo, moneda, fecha, comprobante (PDF/imagen ≤10 MB), contrato firmado (PDF), notas. «Registrar venta» (confirma): stand→Vendido; lead en Vendido (origen `carga_admin`); reserva `vendido`; auditoría. **Si un stand ya no está disponible, no se registra nada y se indica cuál.**

**Implementado (evidencia):**
- Lista (`PanelApp.tsx` l.879–900): stand+código de oportunidad, estado, monto; botones «Registrar venta directa» (admin) y «Exportar CSV» (l.884–897: empresa_id, stand_id, paquete_id, estado, monto, anticipo, ejecutivo_id).
- Ventana de reserva (l.1024–1043): estado, oportunidad, monto; si `status === 'reservado'`: «Registrar venta» (`updateReservation 'sell'` l.494 → `POST /v1/{admin,exec}/reservations/{id}/sell` con `total_amount*`, `advance_amount`, `notes`, confirmación) y «Liberar reserva» (`'release'` l.516 → `POST .../release` `{reason*, stage:'descartado'}`).
- Venta directa (`createDirectSale` l.525–547 → `POST /v1/admin/reservations/direct-sale`, router `reservations/router.py` l.131–163 → servicio `reservations/service.py` `direct_sale` l.31–155): empresa existente (select), ejecutivo (select de activos, requerido), stands disponibles con paquete por stand, monto total\*, anticipo, notas; confirmación en el botón («Confirmar venta»).
- Backend de venta directa, transaccional y completo: valida **todos** los stands antes de escribir (en orden ascendente de `id`, `with_for_update`), `409 stand_not_available` con `stand_id` si alguno no está disponible y **no registra nada** (l.66–83); crea/reutiliza empresa (con `company_data` y `register_company_candidates` → «avisa de duplicados», l.48–64); lead en `vendido` con `origin="carga_admin"` (l.101–109); `lead_items` con `price_snapshot` vía `resolve_prices` (04 §1.8, l.85–99); reservas `vendido` con `sold_at` (l.113–132); `stand_events` (`REASON_VENTA_DIRECTA`) y `audit_log` `venta_directa_registrada` (l.139–146); empresa → `cliente` (l.137). Soporta `discount_pct`/`final_price` por item, `proof_key`, `contract_key` y `total_amount` sobrescribible.
- «Cancelar venta» backend: `POST /v1/admin/reservations/{id}/cancel` (`reservations/router.py` l.102–128) → `stands/service.py` `cancel_sale` (vendido→disponible, reserva `cancelado`, lead a la etapa elegida con motivo, `stand_events` + auditoría) o `release_reservation` si aún no está vendida. **Solo admin** ✓.
- Reglas de venta: `sell_reservation` exige monto > 0 y **comprobante si hay anticipo** (`stands/service.py` l.441–443, `422 proof_required`); `release_reservation` (l.498–527) permite etapa destino entre `nuevo…negociacion|descartado` (`schemas.py` `ReleaseReservation.stage` l.31–36).

**Falta:**
- **«Cancelar venta» en la UI** (endpoint y reglas existen; no hay botón). Irónicamente `errors.ts` l.302 se la recomienda al usuario.
- En la ventana de la reserva: **comprobante y contrato** (ver/adjuntar), **historial**, y elegir la **etapa destino al liberar** (el UI manda siempre `stage:'descartado'`, `PanelApp.tsx` l.520, aunque el backend acepta etapa anterior).
- Columnas de lista: **empresa, paquete, ejecutivo** (solo se ven ids al abrir).
- Venta directa — campos ausentes en UI y/o API: **empresa nueva** (el backend acepta `company:{...}` y la crea con aviso de duplicados, pero el form solo ofrece empresa existente; reconocido en docs §4.6), **contacto** (nombre/cargo/correo/WhatsApp), **moneda**, **fecha**, **cálculo automático del monto** (04 §1.8) con motivo de edición, **comprobante y contrato** (el backend acepta `proof_key`/`contract_key` pero no hay endpoint de subida — requiere R2, reconocido en §4.6), y la demostración del **«aviso de duplicados»** al elegir/crear empresa.
- «Exportar» como botón con el detalle documentado (el CSV exportado incluye `empresa_id` como `lead_id`, ver errores).

**Errores detectados:**
- En la lista, una reserva **`cancelado` se muestra como «Reservado»** (`PanelApp.tsx` l.893: `reservation.status === 'vendido' ? 'Vendido' : 'Reservado'`) — información incorrecta.
- El CSV de reservas exporta la columna «empresa_id» con el valor de `lead_id` (l.888) — encabezado engañoso.
- La venta directa **no calcula ni muestra el monto total** pese a que el backend lo calcula (`computed_total`) y lo devuelve; el admin teclea el total a mano y el backend **lo sobrescribe sin exigir motivo** (`reservations/service.py` l.134–135; el esquema `DirectSale` no tiene campo de motivo) — contradice §3.5.1 («editable con motivo»).
- `executive_id` es **opcional** en el esquema backend (`DirectSale.executive_id`, `schemas.py` l.70) aunque los docs lo marcan obligatorio; el UI lo hace obligatorio (mitigado del lado cliente).
- Si un stand de la venta directa no está disponible, el error traducido es genérico «El stand ya no está disponible» (`errors.ts` l.105–108) y **no indica cuál** (el `problem` sí lleva `stand_id`, pero `translateProblem` no lo usa) — incumple «se indica cuál».

**Detalle funcional:**
- `Confirmar venta` → hace: Reservado → Vendido | envía: `POST /v1/{admin,exec}/reservations/{id}/sell` `{total_amount*, advance_amount, notes}` (el UI no envía `proof_key`/`contract_key`) | recibe: `Reservation` | cómo: confirmación; validación backend (reserva debe estar `reservado` → `409 not_reservado`; monto > 0; **si hay anticipo > 0 exige comprobante** → 422 `proof_required` ← esto bloquea ventas con anticipo desde el UI actual al no poder adjuntar) | a quién: API | condiciones: stand → vendido, lead → vendido, `sold_at`, `stand_events`+auditoría (`REASON_VENTA`).
- `Liberar stand` → hace: Reservado → Disponible | envía: `POST .../release` `{reason*, stage}` | recibe: `{status:'liberado'}` | cómo: motivo obligatorio (mín. 1 car.) | a quién: API | condiciones: reserva → `cancelado`; lead → `descartado` (el UI fija esta etapa) u otra anterior si se enviara; `409` si la reserva ya no está `reservado`.
- `Cancelar venta` (solo admin) → hace: Vendido → Disponible deshaciendo la venta | envía: **no se expone en el UI**; backend `POST /v1/admin/reservations/{id}/cancel` `{reason*, stage}` | recibe: `{status:'cancelado'}` | cómo: `cancel_sale` exige motivo y etapa; auditado `stand_disponible` con `REASON_CANCELACION` | a quién: API | condiciones: solo admin; no hay confirmación ni motivo porque no hay UI.
- `Registrar venta directa` → hace: venta sin bloqueo/reserva previa | envía: `POST /v1/admin/reservations/direct-sale` `{company_id, executive_id*, items:[{stand_id,package_id}], total_amount*, advance_amount, notes}` | recibe: `{lead, reservation, stands[]}` (el UI solo muestra «Venta directa registrada.») | cómo: todo o nada en transacción; orden ascendente de id para evitar interbloqueos; precio por `resolve_prices` (paquete reemplaza precio; admin puede superar tope de descuento) | a quién: API | condiciones: solo admin (`require_roles("admin")`); stand debe estar `disponible` y `enabled` — si no, rollback total y `409 stand_not_available`; lead en vendido `carga_admin`; empresa → `cliente`; auditoría `venta_directa_registrada`.

---

### 3.6 Plantillas

**Debe tener (docs):** Lista (nombre, tipo, versión, predeterminada, estado) con tipos: constancia, invitación por correo, invitación comercial, propuesta, contrato, nutrición. Botones: «Nueva plantilla»/«Duplicar»/«Archivar» (layout `membrete` o `invitacion`), «Editar contenido» (editor **por bloques**: nombre\*, asunto, cuerpo\*, «Insertar variable» con lista de `07` §5, validador, vista previa con aviso de desbordamiento, interruptor «Bloqueado» por cláusula en contratos), «Vista previa» (PDF EXPOINCO con datos de ejemplo, layout por tipo), **«Publicar versión»** (aprueba; un contrato con cláusula vacía no se publica), «Restaurar versión»/«Marcar como predeterminada». **Tema y marca:** logo, colores #F5B301/#3A3A3A, textos de encabezado/pie, «Vista previa» y «Publicar tema».

**Implementado (evidencia):**
- `TemplatesPanel.tsx` (112 líneas): lista (nombre, tipo, canal, estado, `current_version_id`), «Nueva plantilla» (`POST /v1/admin/templates` con `name, kind, channel, is_default:false`), editor (Asunto + cuerpo —**texto plano para correo / JSON crudo para PDF**—), «Guardar nueva versión» (`POST /v1/admin/templates/{id}/versions`), lista de versiones con «Editar como nueva versión», «Vista previa» (solo PDF, `POST /v1/admin/templates/{id}/preview` → blob → iframe) y **«Publicar versión»** (`POST /v1/admin/templates/{id}/publish` con confirmación).
- Tipos: `constancia, invitacion, invitacion_comercial, propuesta, contrato, nutricion` (l.7) ✓; canal `pdf`/`correo_texto`; layout implícito `membrete`/`invitacion` según tipo (l.~103, texto informativo).
- Backend de publicación (`templates/service.py` `publish_version` l.182–208): **contrato PDF con cláusulas vacías o ausentes no se publica** (`template_incomplete`/`clauses_required`/`clause_empty`) ✓; plantilla de correo exige asunto (`subject_required`) ✓; publicar fija `current_version_id`, `status=activa`, `approved_by` ✓ («publicar = aprobar»). Auditoría `plantilla_creada`/`plantilla_version_creada`/`plantilla_publicada` (`templates/router.py` l.31–107).
- Vista previa con datos de ejemplo y layout EXPOINCO: `documents/service.py` `render_template_preview`/`example_context` (l.560–608) con precios de ejemplo («si no cabe en una hoja → `document_overflow`»).

**Falta:**
- **«Duplicar»** plantilla (no hay endpoint ni UI).
- **«Archivar»** (estado `archivada` existe en el modelo de estados de `04`/`06` §4, pero no hay endpoint/acción).
- **«Restaurar versión»**: no hay acción de restaurar; solo «Editar como nueva versión» (crea otra versión). Publicar una versión antigua como «restauración» tampoco es directo: el botón «Publicar» solo aparece en versiones sin `approved_by` (`TemplatesPanel.tsx` l.~104).
- **«Marcar como predeterminada»**: `is_default` solo se envía `false` al crear (l.~33); no hay forma de cambiarlo después (el backend limpia otros defaults al crear con `is_default`, `templates/service.py` l.136–149, pero no hay PATCH).
- **Editor por bloques** con «Insertar variable» (lista de `07` §5), validador y **interruptor «Bloqueado» por cláusula**: el editor es un textarea JSON crudo para PDF (contradice §0.6/§3.6: un admin editando JSON es una interfaz técnica). La edición por bloques con `locked` solo existe en el asistente de documentos, no aquí.
- **Tema y marca** completo (logo, colores, encabezado/pie, «Publicar tema»): no existe nada — ni UI ni endpoints.
- Columna **«predeterminada»** en la lista y aviso visible de desbordamiento de hoja (el `document_overflow` llega como error genérico al previsualizar).
- La vista previa de plantillas de **correo** no existe (botón deshabilitado salvo PDF, l.~103).

**Errores detectados:**
- «El editor cargó el contenido inicial del diseño EXPOINCO» (aviso tras crear, l.~37) solo es cierto para `invitacion`/`invitacion_comercial` PDF (el router solo audita versión inicial para esos tipos, `templates/router.py` l.45–50); para el resto el cuerpo arranca vacío y la publicación fallará con `template_incomplete` — mensaje engañoso.
- El «cuerpo» JSON se valida solo al guardar (`JSON.parse` en cliente con error «El cuerpo debe ser JSON válido…»); las reglas de bloques (`block_locked`, `block_unknown`, sintaxis `{% %}`, lista blanca de variables) solo se validan al generar documentos (`documents/templating.py` l.1–180), no al editar la plantilla: el admin puede guardar y publicar una plantilla que luego romperá los documentos (salvo el chequeo de cláusulas del contrato al publicar).

**Detalle funcional:**
- `Publicar versión` → hace: aprueba la versión para uso de todos los ejecutivos | envía: `POST /v1/admin/templates/{id}/publish` `{version_id}` | recibe: `TemplateOut` | cómo: confirmación «Publicar aprueba esta versión…»; rechaza contrato con cláusulas vacías (`clause_empty` con el id del bloque) y correo sin asunto | a quién: API; efecto: `/v1/exec/templates` solo lista `activas` y el asistente solo usa publicadas | condiciones: `approved_by` marca la versión; auditoría `plantilla_publicada`.
- `Guardar nueva versión` → hace: crea borrador versionado | envía: `POST .../versions` `{subject, body, variables_used:[]}` | recibe: `TemplateVersionOut` (nº de versión) | cómo: body JSON para PDF / texto para correo; no valida variables ni bloques | a quién: API | condiciones: toda versión nueva queda `borrador` hasta publicarse.
- `Vista previa` → hace: PDF EXPOINCO con datos de ejemplo | envía: `POST .../preview` `{version_id}` | recibe: PDF (blob → iframe) | cómo: Jinja2 sandbox + WeasyPrint; `document_overflow` si no cabe en una hoja | a quién: API | condiciones: solo canal PDF.

---

### 3.7 Documentos (+ 3.7.1 Asistente «Nuevo documento»)

**Debe tener (docs):** Lista: código, tipo, empresa, **creado por**, estado (generado, enviado, anulado), fecha; filtros por tipo, estado y **ejecutivo**. Ventana flotante: vista previa del PDF y datos usados; «Descargar», «Enviar por correo», «Anular» (solo admin), «Nuevo documento». Asistente en 4 pasos (Empresa+contacto destinatario por defecto principal; Plantilla **publicada**; Contenido y precio —bloques no bloqueados, stands de la oportunidad o elegidos máx. 3 sin bloquearlos, opción de compra, **precio y descuento**, tope `discount.exec_max_pct` para ejecutivos, invitación comercial sin stands—; Vista previa y acción). «Descargar PDF» directo. «Enviar por correo» habilitado solo con correo, **muestra destinatario y asunto para confirmar**, envío automático desde el correo de EMC (n8n) con PDF adjunto y Reply-To del ejecutivo; sin correo → botón «Agrega un correo al contacto» que abre su edición.

**Implementado (evidencia):**
- `DocumentsPanel.tsx` (638 líneas). Lista: código, tipo (etiqueta), empresa, estado, fecha (l.~283–306); filtros de **tipo** (los 4 tipos PDF) y **estado** (l.~253–279). Ventana del documento (l.~573–633): datos (tipo, empresa, estado, creado, enviado), «Vista previa» (iframe), «Descargar PDF» (`GET /v1/{admin,exec}/documents/{id}/download`), «Enviar por correo» (`POST .../send`, solo con status `generado`), «Anular» **solo admin** (confirmación; `POST .../void`), «Nuevo documento» (abre el asistente).
- Asistente con los 4 pasos (l.~309–566): 1) Empresa + contacto destinatario (por defecto «Principal»; carga contactos vía `GET .../companies/{id}/contacts`); 2) Plantilla publicada (filtra `status==='activa'` y tipos PDF, l.~387); 3) Contenido y precio: edición de bloques con **bloques `locked` deshabilitados** (l.~487–503), líneas de stand (máx. 3, sin bloquearlos) con paquete y **descuento %**, sin líneas para `invitacion_comercial` (`needsLines`, l.~83); 4) Vista previa y acción: «Vista previa», «Descargar PDF», «Enviar por correo» (deshabilitado sin correo del contacto, con aviso «Agrega un correo al contacto…»), «Anular» (admin), «Nuevo documento».
- Generación: `POST /v1/{admin,exec}/documents` `{template_id, company_id, contact_id, lines:[{stand_id,package_id,discount_pct}], edited_blocks:[{id,contenido}]}` (l.~133–152) → `documents/service.py` `create_from_template` (l.610–692): valida cartera del ejecutivo (`scope.get_company`), líneas máx. `hold.max_stands` (`_resolve_lines` l.302–334), **descuento** contra `discount.exec_max_pct` (`pricing.resolve_prices` → `403 discount_over_cap` si ejecutivo lo supera; el admin puede), bloques (`templating.apply_edits`: `block_locked`, `block_unknown`, sintaxis `{% %}` prohibida, lista blanca de variables), **contrato con cláusula vacía → error** (`_assert_contract_clauses` l.418–425), render previo con **`document_overflow`** si no cabe en una hoja (l.557), snapshot de datos, estado `generado`.
- Envío (`documents/service.py` `send_document` l.711–778): exige `generado`, contacto con correo (`no_email`), revisa **exclusión y `do_not_contact`** (`suppression_reason_for`), `Reply-To` = correo público del ejecutivo o su correo de acceso (l.732), crea `outbound_messages` `kind=documento` con `document_id` (adjunto lo resuelve n8n vía `GET /v1/internal/documents/{id}/pdf`, `internal/router.py` l.96), `idempotency_key=documento:{id}[:n]`, aviso `outbound-ready` → n8n (AF-03). Respuesta `{to, subject}` que el UI muestra tras enviar.
- Anular (`void_document` l.786–809): estado `anulado`, cancela envíos pendientes (`en_cola`→`cancelado`) — solo admin (router l.136).

**Falta:**
- Columna **«creado por»** y filtro por **ejecutivo** (el dato `created_by` existe en `document_out`).
- **«Datos usados»** del documento en la ventana flotante (el `data_snapshot` viene en la respuesta pero no se muestra).
- Campo **precio** por línea en el paso 3: el backend acepta `final_price` por línea (`DocumentLineIn.final_price`, `schemas.py` l.28) pero el UI solo ofrece `discount_pct` — los docs piden «precio y descuento (agregar o editar)».
- Precargar **stands de la oportunidad** de la empresa en el paso 3 (docs: «de la oportunidad de la empresa o elegidos»): siempre es selección manual y **no se envía `lead_id`** (el backend lo soporta y valida `lead_company_mismatch`).
- **Confirmación de destinatario y asunto antes de enviar** (el envío es inmediato; el resultado «Encolado para…» aparece después).
- Sin correo: el botón no **abre la edición del contacto** (solo avisa; además **no existe endpoint de edición de contactos**).
- **«Insertar variable»/validador** en el paso de contenido (solo un texto de ayuda l.~506).
- Vista previa con **aviso explícito de desbordamiento de hoja** (llega como error de API al generar/previsualizar).

**Errores detectados:**
- El asunto/cuerpo del correo de un documento **no salen del campo «Asunto» de la plantilla** como exige el cierre de Fase 3 de los docs (§3.7 nota): `send_document` arma siempre `"{tipo} {código} — {evento}"` y un cuerpo fijo (l.738–746) ignorando `version.subject`.
- «Enviar por correo» en la ventana de la lista usa el contacto del documento; si el contacto principal no es el elegido al crear, puede deshabilitarse el botón aunque exista otro contacto con correo (usa `contacts[0]`/`wizard.contactId` solo en el paso 4 del asistente, l.~230).

**Detalle funcional:**
- `Generar documento` → hace: crea un documento desde plantilla publicada | envía: `POST /v1/{admin,exec}/documents` (payload arriba) | recibe: `DocumentOut` (código, estado `generado`, `data_snapshot`) | cómo: 4 pasos en un modal; validaciones de bloques/precio/hoja en backend; **no bloquea ni reserva stands** (solo precios) | a quién: API | condiciones: plantilla debe estar `activa` (publicada); el ejecutivo solo su cartera y descuento ≤ tope; contrato con cláusula vacía → `template_incomplete/clause_empty`.
- `Enviar por correo` → hace: encola el correo con PDF adjunto | envía: `POST .../documents/{id}/send` | recibe: `{document_id,status,outbound_id,to,subject}` | cómo: AF-03 (n8n descarga `GET /v1/internal/documents/{id}/pdf`, `Reply-To` del ejecutivo, sin SMTP en la API); idempotente por documento | a quién: contacto de la empresa vía n8n | condiciones: requiere correo registrado y no excluido/no-contactar (`422 suppressed`/`do_not_contact`); si el envío falla definitivamente el documento queda `generado` y se notifica al ejecutivo (AF-05 fallos); documento pasa a `enviado` cuando n8n informa éxito.
- `Anular` → hace: anula y cancela envíos en cola | envía: `POST .../documents/{id}/void` | recibe: `DocumentOut` (`anulado`) | cómo: confirmación «¿Anular este documento? Los envíos pendientes se cancelarán.» | a quién: API | condiciones: **solo administrador** (router l.136); no se puede anular dos veces (`409 document_void`).

---

### 3.8 Envíos

**Debe tener (docs):** Pestañas: **Cola** (mensajes con estado, destinatario, fecha; «Cancelar envío»), **Exclusión** (correos, dominios y teléfonos; «Agregar», «Quitar» con confirmación), **Cuentas de envío** (correo, estado, tope diario, calentamiento; «Enviar correo de prueba»), **Invitaciones** (modo Automático/Manual `invitations.mode`, horas de espera `invitations.wait_hours`, lote, intervalo, ventana y días). Respeto de lote/ventana/tope/exclusión en ambos modos; al enviar, la empresa pasa a «invitada».

**Implementado (evidencia):**
- `OutboundPanel.tsx` (368 líneas) con las 4 pestañas exactas.
- Cola (l.~174–227): asunto, estado (6 estados traducidos), destinatario, tipo, intentos, fecha programada/envío, error; «Cancelar envío» solo en `en_cola` con confirmación → `POST /v1/admin/outbound/{id}/cancel` (`outbound/router.py` l.52–69, audita `envio_cancelado`).
- Exclusión (l.~231–294): alta con tipo `email|dominio|telefono`, valor y motivo → `POST /v1/admin/suppression` (audita `exclusion_agregada`); «Quitar» con confirmación → `DELETE /v1/admin/suppression/{id}` (audita `exclusion_retirada`; solo admin ✓ AF-09).
- Cuentas de envío (l.~298–337): correo, estado, **tope diario** editable (`PUT /v1/admin/sender-accounts/{id}` con `daily_cap`, audita `tope_envio_actualizado`), «Enviar correo de prueba» (`POST .../sender-accounts/{id}/test` → mensaje `interno` a la propia cuenta por la cola, `outbound/router.py` l.129–152).
- Invitaciones (l.~341–367): modo (manual/automático), horas de espera, lote (rango 8–12), intervalo (20–40 min), ventana (`08:30-18:00`) → 3 `PUT /v1/admin/settings/{invitations.mode|wait_hours|sending}` (claves validadas por `SETTING_KEYS`, `settings/service.py` l.14–45). El backend `outbound/invitations.py` aplica lote/intervalo/ventana en modo automático (`schedule_automatic` l.246, invocado por `tick`) y en manual (`invite_companies`).

**Falta:**
- **Calentamiento** de la cuenta (campo documentado en §3.8): el modelo `SenderAccount` expone solo `email,status,daily_cap` (`outbound/router.py` `_sender_out` l.100–106); no hay dato de calentamiento ni en API ni en UI.
- **Reactivar una cuenta pausada**: AF-03 dice «El estado vuelve a `activa` cuando el administrador lo decide desde "Envíos"», pero **no existe endpoint ni acción** (el `PUT sender-accounts` solo cambia `daily_cap`; `_brake_account` en `outbound/service.py` l.189–215 pone `pausada` y no hay camino de vuelta). Una cuenta frenada queda inutilizada para siempre vía panel.
- **«Días»** de la ventana de invitaciones (solo texto libre de ventana; los días viven dentro del string `window`/`days` de `invitations.sending` sin editor propio de días).

**Errores detectados:**
- La pestaña Invitaciones guarda con 3 `PUT` consecutivos sin transacción (`saveInvitations` l.~147–153): un fallo intermedio deja configuración a medias.
- Los inputs de lote/intervalo son texto con formato `8–12` (l.~390–420 en realidad dentro del form): un valor mal escrito cae a defaults silenciosamente.

**Detalle funcional:**
- `Cancelar envío` → hace: cancela un mensaje aún en cola | envía: `POST /v1/admin/outbound/{id}/cancel` | recibe: `outbound_out` (status `cancelado`) | cómo: confirmación; auditoría | a quién: API | condiciones: solo mensajes `en_cola` (`outbound_service.cancel`); AF-03 ya no lo reclama.
- `Agregar/Quitar exclusión` → hace: administra `suppression_list` | envía: `POST /v1/admin/suppression` `{kind,value,reason}` / `DELETE .../{id}` | recibe: registro / 204 | cómo: quitar exige confirmación y **solo admin** (AF-09) | a quién: API | condiciones: todo envío consulta la lista al reclamarse (AF-03 paso 2 → `omitido`/`cancelado`); también respeta `do_not_contact` de la empresa.
- `Tope diario` → hace: limita envíos por cuenta | envía: `PUT /v1/admin/sender-accounts/{id}` `{daily_cap}` | recibe: cuenta | cómo: auditoría con antes/después | a quién: API | condiciones: `_sender_is_available` (`outbound/service.py` l.178) no reclama mensajes si la cuenta no está `activa` o superó el tope.
- `Enviar correo de prueba` → hace: encola prueba a la propia cuenta | envía: `POST .../sender-accounts/{id}/test` | recibe: `{queued,outbound_id}` | cómo: sale por n8n como cualquier correo (`kind=interno`, idempotencia por timestamp) | a quién: la cuenta de envío | condiciones: si no hay cuenta activa el mensaje queda en cola.
- `Configurar invitaciones` → hace: define modo y ritmo de invitaciones | envía: `PUT /v1/admin/settings/invitations.{mode,wait_hours,sending}` | recibe: valores guardados | cómo: AF-04 — en automático `tick` encola elegibles con `wait_hours` desde su registro; en manual solo con «Invitar» | a quién: API → n8n | condiciones: lote 8–12, intervalo 20–40 min, ventana 08:30–18:00 lun–sáb, tope diario y exclusión; envío en texto plano sin adjuntos con frase de baja (AF-03/AF-04); al confirmarse el envío `companies.invited_at` → seguimiento «invitada».

---

### 3.9 Ejecutivos

**Debe tener (docs):** Lista: nombre, correo, WhatsApp, estado, oportunidades abiertas, ventas, última conexión. Solo el admin crea/edita cuentas o cambia su estado. Ventana con formulario y acciones: «Crear» (correo y contraseña que entrega al ejecutivo), «Editar», «Bloquear/Desbloquear» (marca sus oportunidades para reasignar; confirma), «Desactivar» (confirma), «Restablecer contraseña» (visible una vez, usable de inmediato), **«Reasignar cartera» (equitativo o elegido)**, **«Ver desempeño»**. Formulario: nombre\*, correo de acceso\*, contraseña inicial\*, cargo, WhatsApp\* (E.164), correo público (Reply-To y firma), **experiencia**, recibe asignaciones\*, **meta de ventas**, estado\*.

**Implementado (evidencia):**
- Lista (`PanelApp.tsx` l.843–858): nombre visible, correo, WhatsApp («Falta WhatsApp» si no), oportunidades abiertas (`load`, calculado en `users/router.py` `admin_list_executives` l.108–129).
- Crear (modal l.1062–1081, `createExecutive` l.346–371 → `POST /v1/admin/users` con `role:'ejecutivo'`, `password` definida por el admin, `display_name`, `job_title`, `whatsapp_e164` con patrón E.164, `public_email`, `accepts_assignments`): «El ejecutivo ingresa con el correo y contraseña definidos» (contraseña usable de inmediato ✓ `users/service.py` `create_user` l.27–72).
- Editar (`saveExecutive` l.317–344): `PATCH /v1/admin/users/{id}` (nombre, correo) + `PATCH /v1/admin/executives/{id}/profile` (nombre visible, cargo, WhatsApp E.164, correo público, recibe asignaciones).
- Bloquear/Desbloquear/Desactivar (`changeExecutiveStatus` l.373–388, confirmación) → `POST /v1/admin/users/{id}/{block|unblock|deactivate}`; el backend al bloquear/desactivar **marca sus oportunidades para reasignar** (`users/service.py` `set_user_status` l.74–102 → `assignment.mark_for_reassignment`, que audita y notifica `reasignacion_pendiente` al admin, `assignment/service.py` l.113–143) ✓.
- Restablecer contraseña (`resetExecutivePassword` l.390–401, confirmación) → `POST /v1/admin/users/{id}/reset-password`; backend genera contraseña (`secrets.token_urlsafe`), la devuelve **una sola vez** (`new_password`), resetea intentos fallidos y **revoca sesiones abiertas** (`users/service.py` `reset_password` l.105–126) ✓ — usable inmediatamente ✓.
- Solo admin: todos los endpoints cuelgan de `require_roles("admin")` (`users/router.py` l.33).

**Falta:**
- **«Reasignar cartera»** (equitativo o elegido) desde la ventana del ejecutivo: solo existe la reasignación masiva por selección de empresas (§3.2) y `POST /v1/admin/assignment/redistribute` (reasigna leads **sin ejecutivo**, `assignment/router.py` l.21–26) sin consumir; también `POST /v1/admin/leads/{id}/reassign` sin consumir.
- **«Ver desempeño»**: no existe (métricas disponibles en `dashboard.load_by_executive` y `executive_out` sin usar).
- Campos del formulario: **experiencia** y **meta de ventas** (el backend los acepta: `ExecutiveProfilePatch.experience`/`sales_goal`, `users/schemas.py` l.44–51, pero el form de admin no los incluye), y **estado\*** como campo del formulario (solo acciones).
- Columnas de lista: **estado, ventas, última conexión** (`user_out` incluye `last_login_at`, `users/schemas.py` l.74).

**Errores detectados:**
- «Bloquear» solo aparece para cuentas `activo` y «Desbloquear» solo para `bloqueado` (l.980–985): una cuenta `inactivo` no puede reactivarse desde la UI (no hay acción `activate`; `unblock` la pondría `activo` pero el botón no se muestra para `inactivo`).
- La contraseña nueva se muestra en un `<code>` dentro del modal (`issuedExecutivePassword`, l.990) sin opción de copiar y persistiendo en estado hasta cambiar de selección (aceptable pero «visible una vez» es solo convención).

**Detalle funcional:**
- `Crear ejecutivo` → hace: alta de cuenta con credenciales entregables | envía: `POST /v1/admin/users` `{full_name,email,role:'ejecutivo',password,display_name,job_title,whatsapp_e164,public_email,accepts_assignments}` | recibe: `UserOut` | cómo: contraseña elegida por el admin (mín. 8); crea `ExecutiveProfile`; auditoría `usuario_creado` | a quién: API | condiciones: `whatsapp_e164` con validación E.164 en cliente y backend (patrón `^\+[1-9]\d{7,14}$`); el WhatsApp es el número al que se redirige al cliente (asignación); usable de inmediato (sin cambio obligatorio).
- `Bloquear/Desactivar` → hace: cambia estado de la cuenta | envía: `POST /v1/admin/users/{id}/{block,deactivate}` | recibe: `UserOut` | cómo: confirmación; auditoría `usuario_{bloqueado|inactivo}` | a quién: API | condiciones: bloquear/desactivar marca oportunidades para reasignación (`mark_for_reassignment`) y alerta al admin; no ingresa (bloqueado).
- `Restablecer contraseña` → hace: genera contraseña nueva | envía: `POST /v1/admin/users/{id}/reset-password` | recibe: `UserOut + new_password` | cómo: confirmación; se muestra una vez; revoca refresh tokens y limpia bloqueo por intentos | a quién: API | condiciones: funciona de inmediato; auditoría `password_restablecida`.

---

### 3.10 Chat y FAQ

**Debe tener (docs):** Pestañas **Preguntas frecuentes** (pregunta, respuesta, palabras clave, activa; «Nueva», «Editar», «Probar»), **Asistente IA** (habilitado, prompt, reglas —tono, temas permitidos/prohibidos, datos que nunca revela—, mensaje cuando no hay IA, límites; proveedores Gemini/Groq/OpenRouter con orden, habilitado, estado y «Probar conexión»), **Conversaciones** (fecha, intención, derivada; transcripción; «Convertir en lead»).

**Implementado (evidencia):**
- `ChatFaqPanel.tsx` (608 líneas) con las 3 pestañas exactas.
- FAQ: lista (pregunta, palabras clave, activa), «Nueva»/«Editar» (modal con pregunta\*, respuesta\*, palabras clave, activa) → `POST/PATCH /v1/admin/faq` (`faq/router.py` l.33–45), «Probar» (modal con pregunta del visitante → `POST /v1/admin/faq/{id}/test`, `faq/router.py` l.52–67: responde si esta entrada la resuelve, si la resuelve otra, o si pasará al asistente de IA) y «Eliminar» con confirmación → `DELETE /v1/admin/faq/{id}`.
- Asistente IA: `GET/PUT /v1/admin/chat/config` (`chat/router.py` l.32–42) con `habilitado`, `prompt`, `reglas.tono`, `temas_permitidos`, `temas_prohibidos`, `datos_nunca_revela`, `mensaje_sin_ia`, `limites.{max_caracteres,mensajes_por_ip,ventana_minutos}` (todo el formulario coincide con `chat.config` de `settings/service.py` l.36–50). Proveedores: `GET/PUT /v1/admin/llm/providers` + `POST /v1/admin/llm/providers/{id}/test` (`llm_router/router.py` l.22–43) con nombre (Gemini/Groq/OpenRouter), habilitado, **orden (priority)**, modelo del chat, estado/clave/pausa y **«Probar conexión»** (result.ok + detalle). El router elige el primer proveedor habilitado y no pausado por `priority` (`llm_router/service.py` l.5, `select_provider` l.120).
- Conversaciones: `GET /v1/admin/conversations` (fecha, intención, estado derivada/cerrada/abierta, lead vinculado, nº de mensajes), transcripción (`GET /v1/admin/conversations/{id}`) y **«Convertir en lead»** (form empresa/correo/rubro/país/WhatsApp → `POST /v1/admin/conversations/{id}/to-lead`, `chat/router.py` l.61–66) siguiendo el alta AF-01 (comentario del módulo).

**Falta:** prácticamente nada respecto de §3.10. Detalles menores: no hay paginación visible de conversaciones (usa `fetchAllPages`, correcto), y el campo «derivada» se muestra como estado general («Derivada») sin filtro.

**Errores detectados:**
- El modal de edición de FAQ y los modales de «Probar»/conversación usan `panel-modal` **sin `panel-modal-backdrop`** (l.~425, ~470, ~505): se renderizan como bloques dentro de la página, no como ventana flotante centrada — contradice §0.2 (ventanas flotantes).

**Detalle funcional:**
- `Nueva/Editar FAQ` → hace: mantiene la base de respuestas del chat | envía: `POST/PATCH /v1/admin/faq` `{question,answer,keywords[],language:'es',active}` | recibe: `FaqItemOut` | cómo: validaciones de longitud (pregunta 2–300, respuesta ≤4000); eliminación con confirmación | a quién: API → buscador de texto completo del chat público (AF-06) | condiciones: solo entradas activas participan del match público (`faq_service.search`).
- `Probar FAQ` → hace: simula la búsqueda del chat | envía: `POST /v1/admin/faq/{id}/test` `{question}` | recibe: `{matched,rank,answer,best}` | cómo: misma búsqueda full-text (sobre activas e inactivas, `only_active=False`) | a quién: API | condiciones: informa si la resuelve otra entrada mejor.
- `Configurar asistente IA` → hace: define el comportamiento del agente | envía: `PUT /v1/admin/chat/config` (payload completo) | recibe: `ChatConfig` | cómo: claves validadas por whitelist `chat.config` | a quién: API → agente AF-06 | condiciones: prohibiciones del agente (crear leads, bloquear stands, prometer descuentos…) viven en backend (`chat/guard.py`, `docs/06` AF-06) no en este formulario; sin IA se usa `mensaje_sin_ia`.
- `Probar conexión del proveedor` → hace: verifica credenciales/respuesta | envía: `POST /v1/admin/llm/providers/{id}/test` | recibe: `{ok,detail}` | cómo: prueba real contra el proveedor; el router hace pausa automática ante fallos (`_note_failure`, `paused_until`) | a quién: API → proveedor LLM | condiciones: proveedores en orden `priority`; `has_key` indica si hay clave cargada.
- `Convertir en lead` → hace: transforma una conversación en oportunidad | envía: `POST /v1/admin/conversations/{id}/to-lead` `{empresa,correo,rubro,pais,whatsapp}` | recibe: lead creado | cómo: mismo alta que la solicitud pública (AF-01); la conversación queda vinculada al lead | a quién: API | condiciones: solo si la conversación aún no tiene lead (si ya está vinculada solo se informa).

---

### 3.11 Reportes

**Debe tener (docs):** Ocupación (por estado, zona y tipo) · Ventas (monto, anticipos, por paquete, ejecutivo y rubro) · Seguimiento y embudo · Desempeño por ejecutivo (oportunidades, tiempo de primer contacto, ventas, meta) · Origen de leads. Filtros de fecha, ejecutivo, rubro y país; «Exportar CSV».

**Implementado (evidencia):** NINGUNA. No hay pestaña «Reportes» en el menú (`PanelApp.tsx` `TAB_LABELS` l.19–36 ni el array de navegación l.717), ni componente, ni endpoints de reportes en el backend. Los únicos agregados cercanos son `GET /v1/admin/dashboard` (ocupación por estado/zona/tipo, ventas, embudo, carga por ejecutivo — sin filtros de fecha/ejecutivo/rubro/país más allá de `since/until` de ventas) y el CSV de reservas de §3.5. Los docs reconocen su ausencia («los reportes (Fase 5)», §4.6).

**Falta:** la sección completa: los 5 reportes, sus filtros y «Exportar CSV».

**Errores detectados:** ninguno (ausencia total, no contradicción).

**Detalle funcional:** no aplica (no hay funciones implementadas).

---

### 3.12 Configuración

**Debe tener (docs):** Secciones: **Empresa** (razón social\*, NIT\*, correo de envío\*, contacto\*, dirección\*, teléfono, sitio web, logo, datos legales adicionales campo/valor), **Reservas** (duración del bloqueo 30, máximo de stands 3, horas de alerta por lead sin contacto 4, días de alerta por inactividad 7), **Precios** (moneda $us, precio base por m², beneficios básicos del stand, forma de pago, vigencia de propuestas, descuento máximo del ejecutivo 0%), **Horario** (zona horaria, días y horas laborales, ventana operativa), **Evento** (nombre, fecha, lugar, meta de ocupación), **Rubros** (crear, editar, ordenar, activar), **Textos legales** (leyenda de la constancia, frase de baja de invitaciones, aviso de datos), **Usuarios** (administradores: crear, bloquear, desactivar), **Respaldos** (último respaldo y estado, solo lectura).

**Implementado (evidencia):**
- `SettingsPanel.tsx` (483 líneas) con secciones: Empresa, Reservas, Precios, Horario, Evento, **Documentos** (extra), Textos legales, Rubros, Usuarios, Respaldos.
- **Empresa** (l.~283–330): razón social\*, NIT\*, correo de envío\*, contacto\*, dirección\*, teléfono, WhatsApp, ciudad, sitio web, **logo por URL**, datos legales adicionales (pares campo/valor agregar/quitar) → `PUT /v1/admin/settings/org.profile` y `org.legal_fields`.
- **Reservas** (l.~334–346): `hold.minutes` (30), `hold.max_stands` (3), `alerts.new_lead_hours` (4), `alerts.inactive_days` (7) → 4 PUT.
- **Precios** (l.~350–366): `pricing.currency`, `pricing.base_per_m2`, `stand.basic_benefits` (uno por línea), `pricing.payment_terms`, `pricing.proposal_validity`, `discount.exec_max_pct` → 6 PUT.
- **Horario** (l.~370–397): `business.timezone`, `business.hours` (días/desde/hasta), `automation.window` (ventana operativa) — consumidos por `tick` (horas laborales para «lead sin primer contacto», `internal/router.py` `_alert_leads_without_first_contact` l.200–236 y `core/business_hours.py`).
- **Evento** (l.~401–414): nombre\*, fecha, lugar, meta de ocupación → `PUT /v1/admin/event` (la meta alimenta «Avance de meta» vía `Event.goals.ocupacion`).
- **Documentos** (extra no documentado): `document.page` (Carta/A4) — clave válida en `SETTING_KEYS` y usada por el render de PDF.
- **Textos legales** (l.~427–440): `legal.texts.{leyenda_constancia,frase_baja_invitaciones,aviso_datos}`.
- **Rubros** (l.~444–477): crear (`POST /v1/admin/rubros`, 409 `rubro_exists`), editar nombre, **orden** (`priority` numérico), activar/desactivar → `PATCH /v1/admin/rubros/{id}` (audita `rubro_actualizado`; `settings/router.py` l.95–142).
- **Usuarios** (l.~481–506): lista de administradores con **Bloquear/Desbloquear/Desactivar** (confirmación) → `POST /v1/admin/users/{id}/{block,unblock,deactivate}`.
- **Respaldos** (l.~510–520): solo texto informativo (GitHub Actions `pg_dump` → R2, retención 14–30 días) — el estado real «se publica con el workflow `daily`, pendiente de Fase 5».
- Todas las claves pasan por la whitelist `SETTING_KEYS` (`settings/service.py` l.14–56, `404 unknown_key` fuera de ella) y cada PUT audita `ajuste_actualizado` (`settings/router.py` l.39–50).

**Falta:**
- **Crear administradores** en «Usuarios» (docs: «crear, bloquear, desactivar»): el panel solo lista y bloquea/desactiva; el texto del panel dice «La creación de administradores … está en "Ejecutivos"» pero **Ejecutivos solo crea `role:'ejecutivo'`** (hardcode, `PanelApp.tsx` l.354). El backend sí aceptaría `role:'admin'` (`UserCreate.role` pattern `admin|ejecutivo`, `users/schemas.py` l.12). Brecha real.
- **Logo** como carga de archivo (solo URL de texto; la carga binaria requiere almacenamiento, reconocido para foto de perfil en §4.6; aquí ni se menciona la limitación).
- **«Respaldos» con estado real** (último respaldo/antigüedad): pendiente de `daily` (Fase 5) y `daily` está sin implementar (ver 3.1/automatizaciones) — la sección es informativa indefinidamente.
- Ordenar rubros con arrastre (solo campo numérico `priority`).

**Errores detectados:**
- La sección «Documentos» (tamaño de hoja) no figura en la especificación §3.12 (es un añadido; sus claves sí están en `docs/04` §1.1). No es un error funcional, pero el panel se aparta del inventario documentado de secciones.
- `put_setting` **no valida el tipo/valores** de cada clave (acepta cualquier `value` JSON; p. ej. `hold.minutes` negativo se guardaría y luego `get_numeric_setting` lo usaría — mitigado por `min=1` en los inputs del form, pero no en API).

**Detalle funcional:**
- `Guardar sección` → hace: persiste ajustes de la organización | envía: `PUT /v1/admin/settings/{key}` `{value}` por clave (varias claves por sección) | recibe: `{key,value}` | cómo: una petición por clave; auditoría `ajuste_actualizado` por clave; whitelist de claves | a quién: API | condiciones: efectos downstream — `hold.minutes` (duración del bloqueo), `hold.max_stands` (máx. stands en solicitud/documento), `alerts.*` (alertas de `tick`/`daily`), `discount.exec_max_pct` (tope del ejecutivo en documentos y reservas), `business.*` (cálculo de horas laborales), `automation.window` (ventana de n8n), `pricing.*`/`stand.basic_benefits` (precios y beneficios públicos), `legal.texts` (leyendas de documentos e invitaciones).
- `Rubros` → hace: CRUD del catálogo de rubros | envía: `POST /v1/admin/rubros` `{name}`, `PATCH /v1/admin/rubros/{id}` `{name?,priority?,active?}` | recibe: `rubro_out` | cómo: nombre único (409 `rubro_exists`), auditoría en actualización | a quién: API | condiciones: los rubros activos alimentan el formulario público (§1.2) y los selectores del panel.
- `Usuarios (admins)` → hace: bloquea/desactiva administradores | envía: `POST /v1/admin/users/{id}/{block,unblock,deactivate}` | recibe: `UserOut` | cómo: confirmación | a quién: API | condiciones: bloquear/desactivar marca oportunidades para reasignar (aplica a cualquier rol).

---

### 3.13 Auditoría

**Debe tener (docs):** Fecha, usuario, acción, entidad y detalle; filtros; «Exportar». Solo lectura.

**Implementado (evidencia):**
- `AuditPanel.tsx` (114 líneas): columnas acción·entidad·id, fecha, actor («Sistema»/«Usuario N»), `diff` como detalle (JSON). Filtros: **entidad** (input → query `entity` a `GET /v1/admin/audit`, `audit/router.py` l.25–40) y **acción** (select con 14 acciones conocidas, filtrado en cliente). «Exportar» → CSV generado en cliente (fecha, usuario, acción, entidad, entidad_id, detalle, ip).
- Solo lectura ✓ (no hay acciones de escritura). Backend `audit_service.record` se invoca en todas las mutaciones relevantes (stands, ventas directas, usuarios, ajustes, rubros, exclusiones, envíos, plantillas, empresas, duplicados).

**Falta:**
- Filtro por **fecha** y por **usuario** (el backend filtra por `entity`/`entity_id` únicamente; la acción se filtra en cliente tras cargar la primera página).
- Mostrar el **nombre del usuario** (muestra el id: `actor_user_id`, `audit/schemas.py` `audit_out`).

**Errores detectados:**
- La lista usa `apiGet` una sola vez (`AuditPanel.tsx` l.44–50) en lugar de `fetchAllPages`: con el límite por defecto del paginador (50, `core/pagination.py` l.16) **solo se ven los primeros 50 registros** y el filtro de acción y el CSV operan sobre esa página. Además `select(AuditLog)` no ordena explícitamente (usa `id asc` del paginador), es decir, los más antiguos primero — los hechos recientes quedan fuera de la primera página.
- El filtro de acción del select incluye acciones que pueden no coincidir con las realmente emitidas (lista fija de 14; p. ej. `empresa_reasignada`, `usuario_bloqueado`, `plantilla_publicada`, `duplicado_resuelto`, `stand_disabled`, `password_restablecida` no están en el select aunque sí se registran).

**Detalle funcional:**
- `Consultar auditoría` → hace: lista hechos auditados | envía: `GET /v1/admin/audit?entity=…` | recibe: `{items:[AuditEntry],next_cursor}` | cómo: filtro de entidad en servidor, de acción en cliente | a quién: API | condiciones: solo lectura; `actor_kind=sistema|usuario`.
- `Exportar` → hace: descarga CSV de lo visible | envía: nada (client-side) | recibe: — | cómo: BOM UTF-8, `diff` serializado | a quién: navegador | condiciones: solo la página cargada (bug arriba).

---

## Automatizaciones que dispara el admin (docs/06)

**Debe tener (docs):** AF-04 invitaciones (manual por selección y automática por modo), AF-05 documentos (generar/enviar sin aprobación porque la plantilla publicada ya está aprobada), AF-07 venta directa, AF-08 importación, AF-09 baja/exclusión, AF-02 `tick`/`daily`, AF-03 despacho por n8n, AF-11 respaldos.

**Implementado (evidencia):**
- AF-04 manual: `POST /v1/admin/companies/invite` (ver §3.2/§3.8) con elegibilidad, idempotencia `invitacion:{empresa}`, lotes y ventana; automática: `schedule_automatic` invocado por `POST /v1/internal/tick` (`internal/router.py` l.120–153).
- AF-05: ver §3.7 (generación y envío con validaciones de descuento/bloques/hoja; el envío es automático por AF-03 tras «Enviar por correo», sin aprobación del admin para ejecutivos ✓).
- AF-07 venta directa: ver §3.5.1 (todo o nada, orden de ids, auditoría).
- AF-08 importación: ver §3.2.
- AF-09: «Marcar No contactar» → `POST .../companies/{id}/do-not-contact` (`companies/service.py` `do_not_contact` → `repository.mark_do_not_contact` que agrega a `suppression_list`, cancela invitaciones/N1 pendientes y audita) — implementado en backend **pero sin UI**; exclusión manual ver §3.8.
- AF-02 `tick`: implementado (liberación de bloqueos, alerta «stand por expirar» 20 min, «lead sin primer contacto» con horas laborales, invitaciones automáticas, reposición de claims, salud → alertas de sistema). **`daily` NO implementado** (`internal/router.py` l.183–186, 501): faltan «sin actividad» (7 días), alerta de respaldo antiguo y limpieza.
- AF-03: `POST /v1/internal/outbound/claim` y `/outbound/{id}/result` (`internal/router.py` l.72–94) con `claim_token`, `FOR UPDATE SKIP LOCKED`, freno de cuenta por 5 fallos o tope diario (`_brake_account`) — pero sin reactivación desde el panel (ver §3.8).

**Falta:** UI de «No contactar»; implementación de `daily`; reactivación de cuentas de envío; visibilidad del estado de respaldo.

**Errores detectados:** los ya citados: `daily` 501 rompe dos alertas documentadas del Inicio del admin; `suppression` por «No contactar» inaccesible desde el panel pese a existir la API.

**Detalle funcional:**
- `Invitar (manual)` → ver §3.2. | condiciones AF-04: lote/intervalo/ventana/tope/exclusión; texto plano, sin adjuntos, con frase de baja; seguimiento → «invitada» al confirmarse el envío.
- `Publicar plantilla` → ver §3.6. | condiciones AF-05: publicar = aprobar; contrato con cláusula vacía no se publica; ejecutivos usan solo publicadas.
- `Marcar No contactar` (diseñado) → hace: baja y exclusión | envía: `POST /v1/{admin,exec}/companies/{id}/do-not-contact` `{reason}` | recibe: `Company` con `do_not_contact=true` | cómo: marca empresa, agrega correo/teléfono(/dominio) a `suppression_list`, cancela invitaciones y N1 pendientes, audita (AF-09) | a quién: API; efecto en todo AF-03 | condiciones: quitar de la lista requiere admin y queda auditado; **sin UI actualmente**.

---

## Top de brechas (resumen)

1. **3.11 Reportes: sección completa ausente** (menú, UI y endpoints) — reconocida como Fase 5.
2. **Ventana de empresa sin pestañas ni metadatos**: faltan contactos (y no existen endpoints para crear/editarlos/marcar correo inválido), redes, «No contactar» (API existe sin UI), Historial, Envíos, etapas/actividades integradas y las acciones «Reasignar»/«Contacté por WhatsApp» (APIs existentes sin consumir).
3. **3.3 Inventario a medias**: sin «Crear stand», sin «Ajustar precio masivo» (y el endpoint no audita ni previsualiza), sin filtros ni columnas de lista, sin historial/cuenta regresiva/empresa-ejecutivo en la ventana; el selector «Cambiar estado» ofrece transiciones que el backend rechaza (`manual_transition` solo permite → disponible).
4. **«Cancelar venta» no existe en el UI** pese al endpoint admin y a que el propio mensaje de error la recomienda; la reserva `cancelado` se muestra como «Reservado».
5. **Venta directa sin empresa nueva, sin cálculo del monto 04 §1.8, sin motivo de edición, sin moneda/fecha** y sin identificar el stand no disponible en el error.
6. **Plantillas: faltan Duplicar, Archivar, Restaurar versión, Marcar como predeterminada y el Tema/marca completo**; el editor es JSON crudo en lugar de bloques con «Insertar variable» e interruptor «Bloqueado».
7. **`/v1/internal/daily` devuelve 501**: alertas «sin actividad» y «respaldo antiguo» nunca llegan al Inicio; «Respaldos» queda informativo para siempre.
8. **Cuentas de envío sin reactivación ni calentamiento**: una cuenta `pausada` por el freno de AF-03 no puede volver a `activa` desde «Envíos» (contradice AF-03 paso 5).
9. **Inicio sin carga por ejecutivo, ocupación por zona/tipo, filtro de fechas ni «Exportar resumen»** (todo calculado en backend y sin consumir).
10. **Auditoría truncada a 50 registros** (sin `fetchAllPages`) y sin filtros de fecha/usuario; «Dejar en revisión» en duplicados no se audita ni avisa al ejecutivo.
11. **Configuración → Usuarios no permite crear administradores** (solo ejecutivos) aunque la API lo soporta.
12. **Menú del admin con «Mi perfil» vacío** y sin la pestaña «Reportes»; búsqueda global del topbar ausente (§2).


---
---

# 3 · ROL EJECUTIVO + ACCESO + AUTOMATIZACIÓN

> Fuente: `docs/03` §2 y §4 · `docs/05` §2 · `docs/06`.

# Validación funcional — Rol Ejecutivo + Acceso + Automatización
## Plataforma Comercial EMC Expo El Alto 2027

- **Repo:** `emc-producciones/`
- **Fuentes de verdad:** `docs/03-especificacion-de-paneles.md` (§2 Acceso, §4 Panel Ejecutivo), `docs/05-flujos-por-rol.md` (§2 Ejecutivo, §4 Etapas), `docs/06-flujos-de-automatizacion.md` (AF-01…AF-11, §3 Workflows n8n).
- **Fecha de validación:** 2026-12-08
- **Método:** lectura selectiva de documentación y del código fuente (frontend + backend + `n8n/workflows`). Toda afirmación de "Implementado" cita ruta de archivo/endpoint. Lo no hallado se declara explícitamente en "Falta".

> Nota de alcance: las rutas de código se dan relativas a `emc-producciones/`. Este documento se escribe de forma incremental; las secciones se anexan a medida que se verifican.

---

# A) ACCESO (docs/03 §2)

**Debe tener (docs):**
1. Formulario único correo + contraseña (sin selector de rol ni segunda pantalla).
2. La API determina el rol y abre el panel correspondiente.
3. Restauración de sesión al recargar mediante cookie httpOnly de refresco; token de acceso de la pestaña permite recuperar el panel durante su vigencia.
4. Cinco intentos fallidos → bloqueo 15 minutos.
5. «¿Olvidó su contraseña?» → mensaje neutro (`POST /password/forgot`).
6. Restablecer con enlace de un solo uso de 30 minutos (`POST /password/reset`) que revoca las sesiones abiertas.
7. El primer ingreso abre directamente el panel; no se exige cambio de contraseña.
8. Estructura común: barra superior (logo, búsqueda global, campana de notificaciones, menú de usuario), menú lateral colapsable con hamburguesa en móvil.

### A1. Formulario único correo + contraseña y rol determinado por la API

**Debe tener (docs):** Un único formulario solicita correo y contraseña; la API determina el rol y abre el panel correspondiente, sin selector de rol ni segunda pantalla de acceso. El administrador entrega las credenciales del ejecutivo.

**Implementado (evidencia):**
- Formulario único: `frontend/src/components/PanelApp.tsx` (`if (!user) return … <form className="panel-login" onSubmit={login}>` con campos `email` y `password` únicamente). No hay selector de rol ni segunda pantalla.
- `frontend/src/pages/panel/index.astro` monta un único `PanelApp` para ambos roles (una sola ruta `/panel`).
- API: `POST /v1/auth/login` (`backend/app/modules/auth/router.py` → `login`) devuelve `TokenResponse` con `user` (incluye `role`); el rol lo emite el backend (`backend/app/core/security.py` → `create_access_token(user_id, role)` lo incluye también en el JWT).
- Apertura del panel según rol: `PanelApp.tsx` → `loadPanel(user)` elige prefijo `/v1/admin` o `/v1/exec` según `current.role`, y el menú/pantallas se filtran por `user.role === 'admin'`.
- Permisos de servidor por rol: `backend/app/core/deps.py` → `require_roles(...)`; aislamiento de cartera en `backend/app/core/scope.py`.

**Falta:** Nada del punto documentado. (Ver B1 para el desajuste del menú del ejecutivo frente a §4.)

**Errores detectados:** Ninguno funcional. Observación menor: el JWT lleva `role`, pero `get_current_user` (`deps.py`) relee el usuario de la BD y no confía en el `role` del token → correcto (rol fresco).

**Detalle funcional:**
- `login()` (`PanelApp.tsx`) → hace: envía credenciales y carga el panel | envía: `POST /v1/auth/login` {email, password} | recibe: `TokenResponse {access_token, expires_in, user}` | cómo: `apiPost` JSON con `credentials:'include'` (la cookie de refresco se fija en la respuesta) | a quién: API propia | condiciones: si falla muestra la traducción de `errors.ts` («El correo o la contraseña no son correctos.»).
- `authenticate(session, email, password)` (`backend/app/modules/auth/service.py`) → hace: valida credenciales y estado de la cuenta | envía: nada | recibe: `User` | cómo: Argon2id (`verify_password`); con correo inexistente verifica un hash de referencia `_DUMMY_HASH` para no revelar existencia (timing) | a quién: BD | condiciones: 401 `invalid_credentials` si no coincide; 403 `account_locked`/`account_blocked`/`account_inactive`; limpia `failed_logins` y fija `last_login_at` en el éxito.
- `issue_tokens(session, user, user_agent, ip)` → hace: crea par de tokens | envía: nada | recibe: `(access, expires_in, refresh crudo)` | cómo: JWT de acceso (`create_access_token`) + refresh aleatorio guardado **hasheado** (`RefreshToken.token_hash`) con `expires_at = refresh_days` | a quién: BD | condiciones: registra `user_agent` e `ip` del cliente.

### A2. Restauración de sesión (cookie httpOnly de refresco + token de la pestaña)

**Debe tener (docs):** La sesión se restaura al recargar mediante cookie httpOnly de refresco; el token de acceso de la pestaña permite recuperar el panel durante su vigencia si el navegador no reenvía la cookie.

**Implementado (evidencia):**
- Cookie httpOnly: `backend/app/modules/auth/router.py` → `_set_refresh_cookie` fija `httponly=True`, `path="/v1/auth"`, `secure`, `samesite`, `max_age = refresh_days`. `POST /v1/auth/refresh` la lee (`_raw_refresh_from_request`) y rota el token.
- Cliente: `frontend/src/lib/api.ts` → `restoreSession()` llama primero `POST /v1/auth/refresh` (con `credentials:'include'`); si 401 `missing_refresh_token`, cae al token de `sessionStorage` (`emc_panel_access_token`) con `GET /v1/auth/me` para recuperar el panel. Si el refresh falla por token inválido, limpia el token.
- Reintento automático en cada llamada: `apiFetch` renueva el access token ante un 401 (excepto rutas `/v1/auth/`) con `refreshAccessToken()`.
- Arranque del panel: `PanelApp.tsx` → `restorePanelSession()` en `useEffect` (con guardia `isActive` y flag `sessionRestoreInFlight` para no duplicar).

**Falta:** Nada.

**Errores detectados:** Ninguno. Detalle: `restoreSession()` solo limpia el token de la pestaña cuando el error es 401 y no es `missing_refresh_token`; un fallo de red (`network_error`, status 0) se propaga y `PanelApp` muestra «Panel temporalmente no disponible» con botón «Reintentar sesión» → comportamiento razonable.

**Detalle funcional:**
- `rotate_refresh(session, raw_token)` → hace: rota el refresco | envía: nada | recibe: `(user, access, expires_in, nuevo refresh)` | cómo: busca por `token_hash`; rechaza si está revocado o vencido (`AuthError('invalid_refresh_token')`); exige `user.status == activo`; revoca el usado y emite otro | a quién: BD | condiciones: rotación estricta (un refresh sirve una vez).
- `restoreSession()` (`api.ts`) → hace: restaura sesión al recargar | envía: `POST /v1/auth/refresh` (cookie) | recibe: `TokenResponse` o `null` | cómo: fallback a `sessionStorage` + `/v1/auth/me` | a quién: API | condiciones: memoizado (`sessionRestoreInFlight`) para remontajes de React.
- `logout()` (`PanelApp.tsx`) → hace: cierra sesión | envía: `POST /v1/auth/logout` con Bearer | recibe: 204 | cómo: `revoke_refresh` del token de la cookie y `_clear_refresh_cookie` | a quién: API | condiciones: limpia también todo el estado local del panel.

### A3. Bloqueo tras 5 intentos fallidos (15 minutos)

**Debe tener (docs):** Cinco intentos fallidos bloquean 15 minutos.

**Implementado (evidencia):** `backend/app/modules/auth/service.py` → constantes `MAX_FAILED_LOGINS = 5`, `LOCK_MINUTES = 15`; en `authenticate`, cada fallo incrementa `user.failed_logins` y al llegar a 5 fija `locked_until = now + 15 min`. Al inicio de `authenticate` se rechaza con 403 `account_locked` si `locked_until > now`. El éxito resetea `failed_logins = 0` y `locked_until = None`. Interfaz: `frontend/src/lib/errors.ts` → `account_locked`: «La cuenta está bloqueada temporalmente por intentos fallidos. / Espera 15 minutos…».

**Falta:** Nada. Nota: `reset_password` también desbloquea (`failed_logins = 0`, `locked_until = None`) → coherente.

**Errores detectados:** Ninguno crítico. Matiz: el contador no se incrementa cuando la cuenta ya está bloqueada/inactiva (solo ante contraseña incorrecta) → aceptable; y no hay ventana de tiempo para el contador (5 fallos acumulados, no 5 en 10 min), igual al doc.

**Detalle funcional:**
- `authenticate()` (rama de bloqueo) → hace: aplica y respeta el bloqueo | envía: nada | recibe: estado del usuario | cómo: `user.locked_until > now` → 403 `account_locked`; `status == bloqueado/inactivo` → 403 | a quién: cliente | condiciones: umbral 5 fallos, duración 15 min, se persiste con `session.commit()` en el propio fallo.

### A4. «¿Olvidó su contraseña?» → mensaje neutro (`POST /password/forgot`)

**Debe tener (docs):** Recuperar contraseña con mensaje neutro (`POST /password/forgot`).

**Implementado (evidencia):**
- `backend/app/modules/auth/router.py` → `POST /v1/auth/password/forgot` (202) llama a `check_rate_limit` y `request_password_reset`; responde `{"status": "ok"}` exista o no el correo.
- `backend/app/modules/auth/service.py` → `request_password_reset`: si el correo no existe o el usuario no está activo **no hace nada** (respuesta idéntica).
- Interfaz: `PanelApp.tsx` → botón «¿Olvidó su contraseña?» alterna el formulario `requestRecovery`; el aviso es neutro: «Si ese correo está registrado, recibirá un enlace para restablecer la contraseña.».

**Falta:** Nada.

**Errores detectados:** Ninguno. (La neutralidad se conserva también en el timing: con correo inexistente no se crea token ni se encola correo, pero la respuesta HTTP es idéntica.)

**Detalle funcional:**
- `requestRecovery()` (`PanelApp.tsx`) → hace: pide el enlace de restablecimiento | envía: `POST /v1/auth/password/forgot` {email} | recibe: `{status:'ok'}` | cómo: `apiPost` sin auth | a quién: API | condiciones: siempre muestra el mismo aviso; oculta el formulario tras el envío (`setRecovering(false)`).
- `request_password_reset(session, email)` → hace: crea token de un solo uso y encola el correo | envía: `outbound_service.enqueue(kind='interno', to_address=user.email, subject='Restablecimiento de contraseña', body con enlace, idempotency_key='password-reset:{hash16}')` | recibe: nada | cómo: `PasswordResetToken` con `token_hash` (hash de refresh) y `expires_at = +30 min`; enlace `{panel_url}/?reset_token={raw}` | a quién: correo del usuario (sale por AF-03/n8n) | condiciones: solo si el usuario existe y está `activo`; correo en texto plano con la frase «Si usted no lo pidió, ignore este mensaje».
- `check_rate_limit(ip, email)` (`backend/app/core/public_guard.py`) → hace: limita la tasa de la solicitud | recibe: IP y correo | cómo: límite por IP/correo | a quién: — | condiciones: 429 `rate_limited` si excede (traducido en `errors.ts`).

### A5. Restablecer contraseña con enlace de un solo uso de 30 minutos que revoca sesiones

**Debe tener (docs):** `POST /password/reset` con enlace de un solo uso de 30 minutos; además revoca las sesiones abiertas.

**Implementado (evidencia):**
- `backend/app/modules/auth/service.py` → `RESET_TOKEN_MINUTES = 30`; `reset_password` comprueba `record is None or record.used_at is not None or record.expires_at <= now` → 400 `invalid_reset_token`; marca `used_at` (un solo uso), reescribe `password_hash`, limpia bloqueo y **revoca todos los `RefreshToken` no revocados del usuario**.
- `backend/app/modules/auth/router.py` → `POST /v1/auth/password/reset` aplica `check_password_policy` y devuelve `UserOut`.
- Interfaz: `PanelApp.tsx` lee `reset_token` de la URL (`URLSearchParams(window.location.search)`) y muestra el formulario «Nueva contraseña» (`applyResetToken`) con confirmación; tras el éxito limpia la URL (`window.history.replaceState`).

**Falta:** Nada del alcance del acceso. Observación: el token se envía por `outbound_messages`, es decir, el correo depende de que AF-03/n8n esté operativo (si n8n está detenido, el mensaje queda `en_cola` y el usuario no recibe el enlace hasta que se reanude).

**Errores detectados:** Ninguno funcional en el código. Matiz de UX/seguridad menor: el enlace se construye con `panel_url` y, si `panel_url` no está configurado, se usa `/?reset_token=…` (relativo) → el correo podría contener un enlace no absoluto.

**Detalle funcional:**
- `reset_password(session, token, new_password)` → hace: aplica la nueva contraseña | envía: nada | recibe: `User` | cómo: compara `token_hash = hash_refresh_token(token)`; exige usuario `activo` | a quién: BD | condiciones: token vencido/usado → 400 `invalid_reset_token`; revoca **todas** las sesiones abiertas (incluida la del propio navegador, que deberá volver a entrar).
- `applyResetToken()` (`PanelApp.tsx`) → hace: envía la nueva contraseña | envía: `POST /v1/auth/password/reset` {token, new_password} | recibe: `UserOut` | cómo: valida coincidencia de las dos contraseñas antes de enviar | a quién: API | condiciones: mensaje «Contraseña restablecida. Ya puede ingresar.» y vuelta al formulario de acceso.
- `check_password_policy(password)` (`backend/app/core/security.py`) → hace: valida la política de la contraseña | recibe: contraseña | cómo: devuelve un código de error (`password_too_short`/`password_too_long`, etc.) | a quién: router → 422 | condiciones: se aplica en `/password/change` y `/password/reset`.

### A6. Primer ingreso sin cambio de contraseña obligatorio

**Debe tener (docs):** El primer ingreso abre directamente el panel; no se exige un cambio de contraseña.

**Implementado (evidencia):** No existe ningún flag de «cambio obligatorio» en `backend/app/modules/users/models.py` ni en `auth/service.py` (solo `must_change` no aparece; verificado con grep: sin campos de cambio forzado). Tras `login`, `PanelApp.tsx` llama a `loadPanel(session.user)` y `setUser` → abre directamente el panel con el tab `inicio`. `change_password` solo se invoca desde el perfil.

**Falta:** Nada.

**Errores detectados:** Ninguno.

**Detalle funcional:**
- `changePassword()` (`PanelApp.tsx`) → hace: cambia la contraseña desde el perfil | envía: `POST /v1/auth/password/change` {current_password, new_password} | recibe: `UserOut` | cómo: Bearer + cookie; revoca las demás sesiones | a quién: API | condiciones: exige la contraseña actual (401 `invalid_credentials` si no coincide).
- `change_password(session, user, current, new, keep_refresh_raw)` → hace: cambia la contraseña | envía: nada | recibe: — | cómo: revoca todos los refresh salvo el de la sesión que hace el cambio | a quién: BD | condiciones: las otras pestañas/sesiones quedan fuera.

### A7. Estructura común de la interfaz (barra superior y menú lateral)

**Debe tener (docs):** Barra superior (logo, búsqueda global por empresa, contacto o código, campana de notificaciones, menú de usuario) y menú lateral colapsable con botón hamburguesa en móvil.

**Implementado (evidencia):**
- `PanelApp.tsx` → `<header className="panel-topbar">` con logo «EMC · Panel comercial», campana `<NotificationsBell user={user} …/>` y menú de usuario (nombre + «Salir»); `<button className="panel-menu-toggle" aria-label="Abrir menú/Cerrar menú" aria-expanded aria-controls="panel-navigation">` (hamburguesa) y `<nav id="panel-navigation" className={panel-nav${menuOpen ? ' is-open' : ''}}>` (colapsable).

**Falta:** **Búsqueda global por empresa/contacto/código** — no se encontró ningún campo de búsqueda global en la barra superior (`panel-topbar` solo lleva marca, campana y usuario). La lista de Empresas tiene filtro local, pero no una búsqueda global en la barra.

**Errores detectados:** Ninguno (es un hueco de alcance, no un defecto de ejecución).

**Detalle funcional:**
- `NotificationsBell` (`frontend/src/components/NotificationsBell.tsx`) → hace: campana de notificaciones con contador de sin leer y marcado de leídas | envía: llamadas de notificaciones (ver B7) | recibe: lista de notificaciones | cómo: componente React en la barra superior | a quién: API `/v1/{admin|exec}/notifications` | condiciones: `onOpenTab` navega a la pestaña relacionada.

---

# B) PANEL EJECUTIVO (docs/03 §4)

## B1. Menú del panel ejecutivo

**Debe tener (docs):** Inicio · Empresas · Plano · Reservas y ventas · Documentos · Mis reportes · Mi perfil. Optimizado para móvil.

**Implementado (evidencia):** `frontend/src/components/PanelApp.tsx` (línea ~717) arma el menú con `TAB_LABELS`:
- Para `role !== 'admin'` el menú visible es: **Inicio · Empresas · Importar · Plano e inventario · Oportunidades · Reservas y ventas · Documentos · Mi perfil**.
- Nombres en `TAB_LABELS`: `inicio:'Inicio'`, `empresas:'Empresas'`, `importar:'Importar'`, `stands:'Plano e inventario'`, `oportunidades:'Oportunidades'`, `reservas:'Reservas y ventas'`, `documentos:'Documentos'`, `perfil:'Mi perfil'`.
- Oculto para ejecutivo (solo `user.role === 'admin'`): `duplicados`, `paquetes`, `ejecutivos`, `plantillas`, `envios`, `chat`, `configuracion`, `auditoria`.

**Falta:**
- **«Mis reportes»**: no existe ninguna pestaña ni componente de reportes para el ejecutivo (`PanelTab` no incluye `reportes`). Coincide con §4.6 (reportes en Fase 5), pero §4.5 del alcance nominal sí lo pide.
- Etiqueta «Plano» vs «Plano e inventario» y menú extra «Oportunidades»/«Importar» no previstos en §4 (cosmético; el acceso a importar sí está previsto en §4.2 como botón).

**Errores detectados:** Ninguno funcional. Sí una inconsistencia de alcance: §4.6 afirma que la cartera del ejecutivo tiene «pestaña de duplicados con vincular, mantener distintos, fusionar o dejar en revisión», pero el código la renderiza **solo para administrador** (`{tab === 'duplicados' && user.role === 'admin' && <DuplicatesPanel …>}` y el botón «Revisar duplicados» también es admin-only). `frontend/src/components/DuplicatesPanel.tsx` no tiene control de rol propio.

**Detalle funcional:**
- Renderizado condicional del menú (`PanelApp.tsx`) → hace: mostrar solo las pestañas del rol | envía: — | recibe: `user.role` | cómo: literales condicionales en el array del `<nav>` | a quién: — | condiciones: un ejecutivo que escriba `tab='configuracion'` a mano no obtiene nada (renderizado admin-only) y las rutas del backend rechazan con 403 (`require_roles`).

## B2. Inicio (§4.1)

**Debe tener (docs):** Tarjetas (oportunidades activas, nuevas sin contactar, propuestas enviadas, reservas, ventas, monto), progreso frente a la meta, «Hoy» (próximas acciones y vencidas) y alertas (lead sin primer contacto, inactividad, bloqueos por expirar).

**Implementado (evidencia):**
- Tarjetas del ejecutivo: `PanelApp.tsx` (bloque `tab === 'inicio'`, rama `: <>…</>`): «Oportunidades activas» (`activeLeads`), «Nuevas sin contactar» (`newLeads` = etapa `nuevo` sin `first_contact_at`), «Propuestas enviadas» (`proposalLeads`), «Reservas» (reservas `reservado`), «Ventas» (`soldReservations.length`), «Monto vendido» (`formatReservationTotals('total_amount')` agrupado por moneda), «Avance de meta» (`homeSummary.cards.sales / homeSummary.sales_goal` → «N ventas» o «Sin meta»).
- Fuente de meta y alertas: `GET /v1/exec/home` (`backend/app/modules/dashboard/router.py` → `executive_home`, `backend/app/modules/dashboard/service.py:216`), que devuelve `cards` (active, new_uncontacted, proposals, reservations, sales, amount), `sales_goal` (de `ExecutiveProfile.sales_goal`), `today` (hasta 20 leads con `next_action_at` y flag `overdue`) y `alerts`.
- Alertas comerciales calculadas en cliente: «Lead sin primer contacto» (leads `nuevo` sin `first_contact_at`), «Acción de seguimiento vencida» (`dueLeads`: `next_action_at <= now`), «Stand por expirar» (`expiringStands`: bloqueo con ≤ 10 min restantes de los 30). Bloque «Alertas del sistema» con `homeSummary.alerts.items` (máx. 8), etiquetado con `notificationLabel`.

**Falta:**
- **Bloque «Hoy» como tal**: la API sí devuelve `homeSummary.today` (próximas acciones con `overdue`), pero `PanelApp.tsx` **no lo renderiza**; solo muestra las «vencidas» (`dueLeads`) dentro de «Alertas y acciones pendientes». Las **próximas acciones** (futuras) no aparecen en ninguna pantalla.
- Alerta de **inactividad** como elemento propio de Inicio: solo llega dentro de «Alertas del sistema» si el backend la creó (`sin_actividad`); no hay fila dedicada.

**Errores detectados:** Duplicación de fuente de verdad: las tarjetas del panel se recalculan en cliente a partir de las listas cargadas en vez de usar `homeSummary.cards`; puede divergir de la API si una lista está paginada/recortada (`fetchAllPages` tope 40 páginas). El flag `overdue` de la API se ignora y se recalcula con `Date.now()` del navegador (riesgo de desfase de zona horaria del cliente).

**Detalle funcional:**
- `executive_home(db, user)` → hace: arma el Inicio del ejecutivo | envía: — | recibe: `user` | cómo: conteos SQL por `Lead.executive_id` y `Reservation.executive_id`; `today` ordenado por `next_action_at` (limit 20); `alerts = alert_items(db, user)` | a quién: `GET /v1/exec/home` | condiciones: `sales_goal` puede ser `null` (el panel muestra «Sin meta»).
- `formatReservationTotals(field)` → hace: suma montos vendidos agrupados por moneda | envía: — | recibe: `reservations` con `status='vendido'` | cómo: `Map` por `currency` y `toLocaleString('es-BO')` | a quién: tarjeta | condiciones: sin ventas muestra «0».

## B3. Empresas / mi cartera (§4.2)

**Debe tener (docs):** Misma lista y filtros de seguimiento que 3.2, solo empresas propias; ventana flotante con las mismas pestañas sin campos administrativos; botones «Agregar empresa», «Importar» (queda en su cartera), «Invitar» (selección con correo), «Marcar No contactar» (motivo), «Exportar»; **Completar datos**; «Posible duplicado enviado a revisión del administrador».

**Implementado (evidencia):**
- Solo cartera propia: `GET /v1/exec/companies` (`backend/app/modules/companies/router.py`, `require_roles("ejecutivo","admin")`) + `backend/app/core/scope.py` → `companies()` filtra por `Company.owner_executive_id == user.id`.
- Lista + filtros: `PanelApp.tsx` (`tab === 'empresas'`) con checkbox de selección múltiple, filtro por **Seguimiento** (`stageFilter`, las 10 etapas de §4) y fila con `do_not_contact` visible en el texto («· No contactar»).
- «Agregar empresa» → modal `createCompany` (`POST /v1/exec/companies`) con razón social, país, departamento, ciudad, rubro y contacto principal opcional.
- «Importar» → `frontend/src/components/ImportCompaniesPanel.tsx` (`tab === 'importar'`): CSV ≤ 5 MB (`POST /v1/imports`), vista previa con `total / ok / duplicates / errors`, plantilla descargable (`GET /v1/imports/template`) y confirmación (`POST /v1/imports/{id}/confirm`); `backend/app/modules/imports/` + `backend/app/modules/companies/repository.py` (normalización y duplicados).
- «Invitar seleccionadas (n)» → `inviteCompanies` → `POST /v1/exec/companies/invite`; también «Invitar» en la ventana de la empresa.
- «Exportar CSV» → `exportCompanies()` (genera CSV en cliente con empresa, país, ciudad, seguimiento, origen, no_contactar).
- Ventana de empresa: botones «Invitar» y «Generar documento» (abre el asistente en Documentos con `wizardCompany`), y formulario de edición (razón social, país, departamento, ciudad, rubro, NIT, sitio web) → `PATCH /v1/exec/companies/{id}`.
- Backend de exclusión: `POST /v1/{admin|exec}/companies/{id}/do-not-contact` (`backend/app/modules/companies/router.py:106`) → `do_not_contact` → `repository.mark_do_not_contact` (marca `do_not_contact`, agrega correo/teléfono/dominio a `suppression_list`, cancela invitaciones y N1 pendientes con `message.error = "do_not_contact"`).

**Falta:**
- **«Marcar No contactar» (con motivo) en la interfaz del ejecutivo**: el endpoint existe y está habilitado para `ejecutivo`, pero **no hay botón ni formulario** en `PanelApp.tsx` (grep de `do_not_contact` solo aparece en el CSV y en la etiqueta de fila). §4.6 admite solo la acción *masiva* como pendiente; la acción **individual** también falta en UI.
- **«Completar datos»** como acción identificada: el formulario de edición de la empresa cubre parte (NIT, web, rubro, ciudad), pero no hay flujo de «datos faltantes que el cliente no dio» (contacto, WhatsApp, correo) en la ventana de empresa: el formulario de edición no incluye campos de contacto.
- **«Posible duplicado enviado a revisión del administrador»**: la cola de duplicados existe (`backend/app/modules/duplicates/router.py` → `GET /v1/duplicates`, `POST /v1/duplicates/{id}/resolve`; `DuplicatesPanel.tsx`) pero es **solo admin**; el ejecutivo no ve ningún aviso de «posible duplicado» ni la pestaña.
- Filtros avanzados de cartera (§4.6 los declara pendientes) y vista tablero: efectivamente ausentes (solo filtro por etapa).
- La ventana flotante de la empresa no tiene «las mismas pestañas» de §3.2: es un único bloque con acciones y formulario.

**Errores detectados:** Ninguno de ejecución. Inconsistencia documental: §4.6 dice que la cartera del ejecutivo tiene «pestaña de duplicados con vincular, mantener distintos, fusionar o dejar en revisión»; el código la limita al administrador (`DuplicatesPanel` renderizado solo con `user.role === 'admin'`).

**Detalle funcional:**
- `inviteCompanies(companyIds)` → hace: invita por correo a la selección | envía: `POST /v1/{admin|exec}/companies/invite` {company_ids} | recibe: resumen de encolados/omitidos | cómo: `apiPost` con Bearer | a quién: API (el correo sale después por AF-03/n8n) | condiciones: botón deshabilitado sin selección; la elegibilidad (correo válido, sin exclusión, sin invitación previa) la decide el backend (`backend/app/modules/outbound/invitations.py`).
- `createCompany(event)` → hace: crea empresa en la cartera | envía: `POST /v1/exec/companies` con datos + contacto opcional | recibe: `Company` | cómo: `apiPost` | a quién: API | condiciones: la asignación al ejecutivo la hace la API (`owner_executive_id`).
- `saveCompany(event)` → hace: edita la empresa («completar datos» manual) | envía: `PATCH /v1/exec/companies/{id}` | recibe: `Company` | cómo: `apiPatch` | a quién: API | condiciones: `scope.get_company` exige que sea de su cartera (404 si no).
- `mark_do_not_contact(db, user, company_id, reason)` (`backend/app/modules/companies/repository.py:151`) → hace: excluye a la empresa | envía: nada (cancela mensajes) | recibe: `reason` | cómo: `do_not_contact = true`, alta en `suppression_list` (email, dominio, teléfono) y marca `error='do_not_contact'` en mensajes pendientes | a quién: BD | condiciones: requiere `reason`; quitar de la lista solo lo hace el administrador (`DELETE /v1/admin/suppression/{id}`, auditado).
- `ImportCompaniesPanel` → hace: importar CSV | envía: `POST /v1/imports` (archivo) y `POST /v1/imports/{id}/confirm` | recibe: preview (`total/ok/duplicates/errors`) y resumen | cómo: multipart, máx. 5 MB | a quién: API | condiciones: `.xlsx` y mapeo de encabezados no soportados (coincide con §2.2).

## B4. Plano y reservas (§4.3) — «Reservar para un cliente», «Registrar venta», «Liberar»

**Debe tener (docs):** Plano interactivo; clic en un stand abre su ventana (datos del cliente solo en stands propios); «Reservar para un cliente» (stand disponible y oportunidad propia); lista de reservas y ventas (estado, stand, empresa, monto) con «Abrir», «Liberar», «Registrar venta». «Registrar venta» (ventana flotante): stand(s)* de la oportunidad, paquete por stand (opcional), monto total* (precio final de las líneas; editable con motivo), anticipo, moneda*, comprobante* si hay anticipo (PDF/imagen, 10 MB), contrato firmado (PDF, después), notas. «Confirmar venta»: Reservado → Vendido.

**Implementado (evidencia):**
- Plano del panel: `PanelApp.tsx` (`tab === 'stands'`) con `frontend/src/components/StandMap.tsx` (mapa estático con `map_ref`) + cuadrícula de stands; clic → ventana del stand. **`InteractivePlano.tsx` es del sitio público** (`frontend/src/pages/index.astro`), no del panel.
- Lista de reservas y ventas: `tab === 'reservas'` → `GET /v1/exec/reservations` (listado con estado «Reservado/Vendido», stand, código de oportunidad y monto/moneda); al hacer clic se abre la ventana (equivale a «Abrir»).
- «Reservar para un cliente»: existe como **«Reservar stand disponible» dentro de la ventana de la oportunidad** (`reserveStand` → `POST /v1/exec/stands/{stand_id}/reserve` con `lead_id`, `package_id`; `backend/app/modules/reservations/router.py:164` `exec_reserve_stand` → `reservations_service.reserve_stand`, solo stands `disponible`, reserva propia). No está en la ventana del stand.
- «Registrar venta»: formulario en la ventana de la reserva con **Monto total, Anticipo, Notas** y «Confirmar venta» (`updateReservation(event,'sell')` → `POST /v1/{admin|exec}/reservations/{id}/sell`) con confirmación `window.confirm`.
- «Liberar»: formulario «Liberar reserva» con **Motivo** (`updateReservation(event,'release')` → `POST /v1/{exec|admin}/reservations/{id}/release` con `reason` y `stage: 'descartado'`).
- Backend de venta: `backend/app/modules/reservations/schemas.py` → `SellReservation {total_amount*, advance_amount, proof_key, contract_key, notes}`; `ReleaseReservation {reason*, stage}`; `ReserveStand {lead_id*, package_id, discount_pct, final_price, notes}`.

**Falta (frente a §4.3):**
- **«Reservar para un cliente» en la ventana del stand** (el doc pide: clic en stand disponible → elegir oportunidad propia). Hoy la reserva se hace solo desde la oportunidad.
- **Datos del cliente en stands propios**: la ventana del stand muestra solo inventario (estado, área, precio/m², zona, ubicación); no muestra cliente/empresa del stand propio.
- **«Registrar venta» incompleto:** faltan *stand(s) de la oportunidad* (se vende la reserva unitaria), *paquete por stand*, *moneda** (se asume la de la reserva; el formulario no la pide ni la edita), *editable con motivo* (el monto es editable pero sin motivo), *comprobante* si hay anticipo y *contrato firmado*. El backend acepta `proof_key`/`contract_key` (referencias), pero el formulario no los envía y no hay carga de archivos (§4.6 lo declara pendiente por R2).
- En la lista de reservas no hay botones explícitos «Abrir»/«Liberar»/«Registrar venta» por fila (se accede al abrir la ventana).
- La lista muestra `lead.code` pero **no el nombre de la empresa** (§4.3 pide empresa).

**Errores detectados:**
- `updateReservation(event,'release')` envía siempre `stage: 'descartado'`, de modo que **no se puede liberar a una etapa anterior** (§2.5 «Negociación u otra etapa anterior»); el backend sí permite `nuevo|contactado|interesado|propuesta_enviada|negociacion|descartado` (`ReleaseReservation.stage`), pero la UI no ofrece la opción.
- El doc de §4.3 exige moneda* en la venta; el formulario la omite → si la reserva no tiene `currency`, el panel muestra «Moneda no indicada» y la venta queda sin moneda (el modelo `SellReservation` ni siquiera tiene campo `currency`).

**Detalle funcional:**
- `reserveStand(event)` → hace: reserva un stand disponible para la oportunidad abierta | envía: `POST /v1/exec/stands/{stand_id}/reserve` {lead_id, package_id} | recibe: `Reservation` | cómo: `apiPost`; refresca el panel y abre la reserva creada | a quién: API | condiciones: solo stands `enabled && status === 'disponible'` (lista desplegable filtrada); el backend verifica propiedad de la oportunidad y que no haya otra reserva activa (AF-07).
- `updateReservation(event, 'sell')` → hace: registra la venta | envía: `POST /v1/{prefix}/reservations/{id}/sell` {total_amount, advance_amount, notes} | recibe: — | cómo: `window.confirm('¿Confirmar la venta de este stand?')` antes de enviar | a quién: API | condiciones: solo visible si `reservation.status === 'reservado'`; el servicio hace `reservado → vendido`, `sold_at`, lead → Vendido si todos sus stands están vendidos y audita.
- `updateReservation(event, 'release')` → hace: libera el stand | envía: `POST /v1/{prefix}/reservations/{id}/release` {reason, stage:'descartado'} | recibe: — | cómo: `window.confirm('¿Liberar esta reserva?')` | a quién: API | condiciones: motivo obligatorio (max 200); `reservado → disponible`, reserva `cancelado`.
- `saveActivity(event)` → hace: registra actividad con próxima acción | envía: `POST /v1/exec/leads/{id}/activities` {type, summary, next_action_at} | recibe: — | cómo: ventana de la oportunidad | a quién: API | condiciones: alimenta `last_activity_at` (anti-inactividad) y `next_action_at` («Hoy»).
- `changeLeadStage(event)` → hace: cambia la etapa de seguimiento | envía: `POST /v1/exec/leads/{id}/stage` {stage, reason} | recibe: `Lead` | cómo: selector con las 8 etapas de §4 | a quién: API | condiciones: motivo obligatorio al descartar.

## B5. Documentos (§4.4) — asistente de 4 pasos, «Descargar PDF», «Enviar por correo»

**Debe tener (docs):** Lista (código, tipo, empresa, estado, fecha) y «Nuevo documento» (asistente de §3.7.1, solo empresas de su cartera y plantillas publicadas). «Descargar PDF» y «Enviar por correo» sin aprobación del administrador.

**Implementado (evidencia):** `frontend/src/components/DocumentsPanel.tsx` (compartido admin/ejecutivo).
- Lista: `GET /v1/{admin|exec}/documents` (`backend/app/modules/documents/router.py:90-92`, exec permite `admin|ejecutivo`; el alcance lo filtra `scope.documents` por `Document.company_id` de su cartera). Filtros de **Tipo** y **Estado** (`generado/enviado/anulado`); cada fila muestra `code`, tipo (`KIND_LABELS`), empresa (`companies` propias), estado y `created_at` → coincide con «código, tipo, empresa, estado, fecha».
- «Nuevo documento» → asistente de **4 pasos** en una ventana flotante (`panel-steps`): 1) **Empresa** (empresa + contacto, solo de `companies` = cartera propia), 2) **Plantilla** (`template.status === 'activa'` y `PDF_KINDS`; datos de `GET /v1/exec/templates` → `backend/app/modules/templates/router.py:130` `exec_list_templates` → `list_published`), 3) **Contenido y precio** (hasta 3 líneas: Stand, Paquete, Descuento %; bloques editables con `locked` deshabilitado; variables `{{ }}`), 4) **Vista previa y acción**.
- Generación: `POST /v1/exec/documents` (`create_document` → `documents/service.py` `create_from_template`) → estado `generado`.
- «Descargar PDF» → `GET /v1/exec/documents/{id}/download` (PDF bajo demanda con WeasyPrint, `render_pdf`). También «Vista previa» (iframe con el mismo PDF).
- «Enviar por correo» (sin aprobación, ejecutivo habilitado: `exec_router.post("/documents/{id}/send", require_roles("admin","ejecutivo"))`) → `send_document` (`backend/app/modules/documents/service.py:711`) → `outbound_service.enqueue(kind='documento', …)` + `notify_outbound_ready` (AF-03 lo envía por n8n). El paso 4 muestra «Encolado para {to} con asunto «{subject}». El envío sale automáticamente desde el correo de EMC.» y deshabilita el botón si el contacto no tiene correo.
- «Anular» existe pero **solo admin** (UI y `admin_router.post("/documents/{id}/void")`) → coincide con §4.4 (anular es de administrador).

**Falta:**
- Nada de lo explícito en §4.4 (lista, asistente, PDF, envío sin aprobación están). Pendientes declarados en §4.6 que siguen sin implementarse: persistencia del PDF en R2 (hoy se genera bajo demanda).

**Errores detectados:**
- **Asunto/cuerpo del correo de un documento**: §4.6 (Fase 3) dice que salen del campo «Asunto» de la plantilla o, si está vacío, del tipo + código + nombre del evento. El modelo sí tiene `TemplateVersion.subject` (`backend/app/modules/templates/models.py:67`) y `render_template_preview` lo renderiza (`templates/service.py:567`), pero `send_document` **ignora** el campo y construye siempre `subject = f"{label} {document.code} — {event['nombre']}"` y un cuerpo fijo («Le enviamos adjunto el documento…»). Si una plantilla define un Asunto, no se usa.
- El asistente limita a **3 stands** («máx. 3, sin bloquearlos»), coherente con `hold.max_stands`, pero §3.7.1 no precisa tope en documentos; verificado como límite de UI (`wizard.lines.length >= 3`).

**Detalle funcional:**
- `generate(event)` → hace: crea el documento desde una plantilla | envía: `POST /v1/{prefix}/documents` {template_id, company_id, contact_id, lines[{stand_id, package_id, discount_pct}], edited_blocks[{id, contenido}]} | recibe: `DocumentOut` | cómo: solo envía bloques realmente modificados | a quién: API | condiciones: el backend valida permisos (ejecutivo solo su cartera), el tope de descuento (`pricing.exec_max_discount`, `documents/service.py:313`), cláusulas bloqueadas (`block_locked`), variables fuera de lista blanca, cláusulas vacías en contratos y `document_overflow`; el PDF se genera con WeasyPrint y guarda `data_snapshot`.
- `send(documentId)` → hace: encola el correo del documento | envía: `POST /v1/{prefix}/documents/{id}/send` | recibe: `SendDocumentResult {document_id, status, outbound_id, to, subject}` | cómo: `apiPost` sin cuerpo | a quién: API → `outbound_messages` → n8n (`dispatch_outbound`) | condiciones: exige `status == 'generado'` (409 `document_not_generado` si no), contacto con correo (422 `no_email`) y que no esté en `suppression_list`/`do_not_contact` (422 `suppressed`/`do_not_contact`); `idempotency_key = documento:{id}` (con sufijo si ya hubo envíos); `Reply-To` = correo público del ejecutivo.
- `download(documentId)` / `preview(documentId)` → hace: obtiene el PDF | envía: `GET /v1/{prefix}/documents/{id}/download` | recibe: blob PDF | cómo: `apiDownload` + `URL.createObjectURL` | a quién: API | condiciones: render bajo demanda (`render_pdf`); el ejecutivo solo accede a documentos de su cartera (`get_document_for` + `scope.documents`).
- `voidDocument(documentId)` → hace: anula el documento | envía: `POST /v1/admin/documents/{id}/void` | recibe: `DocumentOut` | cómo: `window.confirm` | a quién: API | condiciones: solo administrador; cancela envíos pendientes.

## B6. Mis reportes y perfil (§4.5)

**Debe tener (docs):** Reportes: ocupación general (lectura), mis oportunidades por etapa, mis ventas y mi progreso; «Exportar CSV». Perfil: nombre, foto, cargo, experiencia, WhatsApp (el cambio lo confirma el administrador), correo público; «Cambiar contraseña».

**Implementado (evidencia):**
- **Perfil (sí):** `PanelApp.tsx` (`tab === 'perfil' && user.role === 'ejecutivo'`) con «Nombre visible», «Cargo», «Experiencia», «Correo público», «Referencia de foto» (`avatar_key`, solo texto) y nota «El WhatsApp lo modifica el administrador desde Ejecutivos» (cumple «el cambio lo confirma el administrador»). `saveSelfProfile` → `PUT /v1/exec/profile` (`backend/app/modules/users/router.py` → `put("/profile")`).
- **«Cambiar contraseña» (sí):** segundo formulario en la misma pantalla → `POST /v1/auth/password/change` (ver A6).
- **Reportes (no):** no existe pestaña «Mis reportes», ni consulta de ocupación general, ni «Exportar CSV» de reportes. Lo único cercano: la tarjeta «Avance de meta» de Inicio (`/v1/exec/home`) y los CSV de Empresas/Reservas (este último solo admin).

**Falta:**
- Toda la sección «Mis reportes»: ocupación general (lectura), oportunidades por etapa, ventas, progreso y «Exportar CSV». (§4.6 la declara pendiente para Fase 5, pero §4.5 la exige.)
- **Foto de perfil**: solo `avatar_key` como referencia de texto; no hay carga binaria (§4.6 lo admite).
- **WhatsApp en el perfil propio**: el campo no existe en el formulario (correcto según «lo confirma el administrador»), pero tampoco hay una solicitud de cambio; el doc pide mostrarlo («Perfil: … WhatsApp (el cambio lo confirma el administrador)») y el formulario ni siquiera lo muestra en modo lectura.

**Errores detectados:** Ninguno funcional. Inconsistencia de alcance: `avatar_key` se guarda sin validar ni subir archivo (un texto arbitrario se persiste como «foto»).

**Detalle funcional:**
- `saveSelfProfile(event)` → hace: actualiza el perfil visible | envía: `PUT /v1/exec/profile` {display_name, job_title, experience, public_email, avatar_key} | recibe: `ExecutiveOut` | cómo: `apiPut` con Bearer | a quién: API (`users/router.py` → `put("/profile")`, solo ejecutivo) | condiciones: los campos son opcionales; `display_name` requerido en el formulario.
- `changePassword(event)` → ver A6.

## B7. Campana de notificaciones (§2 / §4.5)

**Debe tener (docs):** Notificaciones en la campana: nuevo lead asignado, stand bloqueado, bloqueo por expirar o expirado, reasignación, alerta de seguimiento. Barra superior con campana (§2).

**Implementado (evidencia):**
- `frontend/src/components/NotificationsBell.tsx` (montado en `panel-topbar`): contador de sin leer (🔔 + badge, «99+»), desplegable con las últimas 15, botón «Actualizar», marcado de leídas al hacer clic y navegación (`onOpenTab`) a `inicio` (o `envios` para `alerta_sistema`). Refresco automático cada 60 s (`setInterval`).
- Tipos etiquetados (`KIND_LABELS`): `nuevo_lead_asignado`, `stand_bloqueado`, `bloqueo_por_expirar`, `bloqueo_expirado`, `reasignacion`, `envio_fallido`, `lead_sin_primer_contacto`, `sin_actividad`, `alerta_sistema`, `cuenta_envio_pausada`, `solicitud_empresa_existente`, `asignacion_sin_candidatos`, `reserva_sin_actividad`.
- API: `GET /v1/{exec|admin}/notifications` (con `unread`, `cursor`, `limit`) y `POST /v1/{exec|admin}/notifications/{id}/read` (`backend/app/modules/notifications/router.py:26-58`), filtradas por `Notification.user_id == user.id`.

**Falta:** Nada de la enumeración de §4.5 (todos los tipos documentados están en `KIND_LABELS`). La «alerta de seguimiento» corresponde a `lead_sin_primer_contacto`/`sin_actividad`/`reserva_sin_actividad`.

**Errores detectados:** Menor: `onOpenTab(item.kind === 'alerta_sistema' ? 'envios' : 'inicio')` — para el **ejecutivo** la pestaña `envios` no existe (solo admin), así que la notificación `alerta_sistema` no lleva a ninguna pantalla útil en el panel ejecutivo. La campana no pagina (solo la primera página de `notifications`).

**Detalle funcional:**
- `load()` → hace: lista notificaciones | envía: `GET /v1/{prefix}/notifications` | recibe: `{items}` | cómo: `apiGet` con Bearer, cada 60 s | a quién: API | condiciones: si falla, la campana muestra «No se pudieron cargar las notificaciones» sin romper el panel.
- `markRead(item)` → hace: marca como leída | envía: `POST /v1/{prefix}/notifications/{id}/read` | recibe: `NotificationItem` actualizado | cómo: solo si `!item.read_at` | a quién: API | condiciones: errores silenciosos (se reintenta en la próxima carga).

---

# C) AUTOMATIZACIÓN (docs/06 + n8n)

**Inventario real de workflows** (`n8n/workflows/`): `dispatch_outbound.json`, `tick.json`, `error_notify.json`. **No existe `daily.json`** (el propio `n8n/workflows/README.md` dice: «`daily` corresponde a Fase 5» y `n8n/README.md` lo lista como «5 (aún no exportado)»). Docs §3 exige 4 workflows.

**Superficie interna real** (`backend/app/modules/internal/router.py`, todo bajo `X-Internal-Key` → `require_internal_key` en `deps.py`, comparación en tiempo constante):
`POST /v1/internal/outbound/claim`, `POST /v1/internal/outbound/{id}/result`, `GET /v1/internal/documents/{id}/pdf`, `POST /v1/internal/tick`, `POST /v1/internal/alerts/system`, `POST /v1/internal/daily` (**501 `not_implemented`**). Cada llamada registra `automation_runs` (`_record`) como latido.

## C1. Solicitud web → constancia + confirmación al cliente + aviso al ejecutivo (AF-01)

**Debe tener (docs):** Con stands: crea la constancia (`generado`, PDF bajo demanda) y deja en `outbound_messages` el correo de confirmación (con constancia adjunta, §5.6) y el aviso al ejecutivo (`en_cola`, `scheduled_at = now()`); sin stands solo el aviso al ejecutivo. Estado: stand → Bloqueado temporal; lead → Nuevo.

**Implementado (evidencia):** `backend/app/modules/leads/service.py` (flujo de `POST /v1/public/requests`):
- Notificación de panel al ejecutivo (`notify_user(kind='nuevo_lead_asignado', dedup_key='lead-asignado:{lead}')`).
- Con stands: `documents_service.create_constancia(...)` (documento `constancia`; `backend/app/modules/documents/service.py:151` `create_constancia`, cuerpo de `docs/03` §5.2).
- Si el contacto tiene correo **y** hay constancia: `outbound_service.enqueue(kind='constancia', to_address=contact.email, subject/cuerpo de _correo_confirmacion (§5.6), idempotency_key=f'constancia:{lead.id}', document_id=document.id)` → n8n adjunta el PDF (workflow `dispatch_outbound`, nodo «¿Tiene constancia adjunta?» → «Descargar PDF de constancia»).
- Aviso interno al ejecutivo: `outbound_service.enqueue(kind='interno', to_address=executive_email, subject='Nueva solicitud web {lead.code}', body=empresa/correo/WhatsApp/stands, idempotency_key=f'aviso-ejecutivo:{lead.id}')`.
- `notify_outbound_ready(db)` al final → webhook `outbound-ready` de n8n.
- Descarga pública de la constancia: `GET /v1/public/requests/{code}/constancia` con URL firmada (`signed_constancia_url`, `validate_constancia_token`).

**Falta:** Nada del flujo principal. (La persistencia del PDF en R2 sigue pendiente; en local se genera bajo demanda, tal y como declara AF-01.)

**Errores detectados:** El correo de confirmación se encola **sin `reply_to`**, mientras AF-03.3 dice que el `Reply-To` debe ser el correo público del ejecutivo (sí se fija en documentos e invitaciones). La confirmación por tanto responde a la dirección del remitente de EMC, no al ejecutivo.

**Detalle funcional:**
- `_correo_confirmacion(...)` → hace: arma asunto y cuerpo del correo de confirmación | envía: — | recibe: código del documento, empresa, contacto, ejecutivo, `hold_minutes` | cómo: texto plano según `docs/03` §5.6 («registramos su solicitud; el detalle está en la constancia adjunta») + `legal.texts.leyenda_constancia` | a quién: cliente | condiciones: solo con stands y correo válido.
- `create_constancia(...)` → hace: crea la constancia | envía: — | recibe: lead, empresa, contacto, stands, ejecutivo, minutos de bloqueo | cómo: documento con `data_snapshot`, estado `generado`, PDF por `render_pdf` bajo demanda | a quién: BD | condiciones: `idempotency_key` en el correo evita duplicados.

## C2. Envío de correo `dispatch_outbound` (único camino de salida)

**Debe tener (docs):** Cada minuto en la ventana y webhook `outbound-ready`; `outbound/claim` → SMTP → `outbound/{id}/result`; exclusión y tope antes de entregar; con `document_id` descarga el PDF y lo adjunta; `Reply-To` = correo público del ejecutivo; invitaciones en texto plano sin adjuntos ni píxel con frase de baja; reintentos 5/15/45 min; fallo definitivo → `fallido` + aviso al ejecutivo (`envio_fallido`); freno de la cuenta (5 fallos duros o tope diario → `pausada`, auditoría `sender_account_pausada` y alerta `cuenta_envio_pausada`).

**Implementado (evidencia):**
- Workflow `n8n/workflows/dispatch_outbound.json`: «Revisar cola cada minuto» (cron `* 8-19 * * 1-6`, lun–sáb), «Webhook outbound-ready» (headerAuth), «Reclamar mensajes en la API» (`POST {{ $env.API_BASE_URL }}/v1/internal/outbound/claim`), «¿Tiene constancia adjunta?» → «Descargar PDF de constancia» (`GET /v1/internal/documents/{document_id}/pdf`), «Enviar correo con PDF» / «Enviar correo de texto» (`emailSend`, `fromEmail = $json.sender.email`), «Confirmar envío en la API» / «Registrar fallo en la API» (`POST /v1/internal/outbound/{id}/result`).
- API: `backend/app/modules/internal/router.py` → `outbound_claim`, `outbound_result`, `document_pdf` (el `claim_token` limita la descarga al envío en curso; 404 sin reclamo vigente).
- Backend: `backend/app/modules/outbound/service.py` → `claim()` (`FOR UPDATE SKIP LOCKED`, `scheduled_at <= now`, marca `enviando` + `claim_token` aleatorio, `attempts += 1`, entrega `sender {email, n8n_credential}`), `report_result()` (`RETRY_BACKOFF_MINUTES = (5, 15, 45)`, `MAX_ATTEMPTS = 4`, luego `fallido`), `_on_delivered()` (documento → `enviado` + auditoría `documento_enviado`; propuesta → lead «Propuesta enviada»; invitación → `companies.invited_at`), `_notify_send_failed()` (aviso `envio_fallido` al ejecutivo), `_brake_account()` (`pausada` + `notify_admins('cuenta_envio_pausada')`), `_sender_is_available()`/`_sent_today()` (tope diario **por cuenta**), `_requeue_stale_claims()` en `tick` (10 min sin resultado → `en_cola`).

**Falta:**
- `Reply-To` en el correo de confirmación de AF-01 (ver C1).
- La ventana de envío 08:30–18:00 de AF-04 no se valida en la API (ver C3).
- Auditoría `sender_account_paused`: el doc escribe `sender_account_pausada`; el código usa acción `sender_account_paused` — verificar nomenclatura en `audit_service.record_system` (no se inspeccionó en detalle).

**Errores detectados:**
- **Cron vs ventana documentada:** el workflow corre `* 8-19 * * 1-6` (08:00–19:59) mientras `automation.window` es 08:00–20:00 (`internal/service.py` `inside_operational_window`); los mensajes programados entre 19:00 y 20:00 solo saldrán si el cron se amplía o en la siguiente ventana.
- `claim()` toma **siempre la primera cuenta** (`ORDER BY SenderAccount.id LIMIT 1`) y no rota entre cuentas; si esa cuenta está `pausada` no se reclama nada (aunque haya otra cuenta activa).

**Detalle funcional:**
- `claim(db, limit)` → hace: entrega lotes a n8n | envía: lista de mensajes | recibe: `limit` (def. 10) | cómo: `FOR UPDATE SKIP LOCKED`; antes de entregar aplica `suppression_reason` (→ `omitido`) y `do_not_contact` (→ `cancelado`) | a quién: n8n | condiciones: sin cuenta disponible bajo tope → `[]` (y si superó el tope, `_brake_account(reason='daily_cap')`).
- `report_result(db, message_id, claim_token, status, error)` → hace: registra el resultado | envía: — | recibe: `status` (`enviado`/otro) y `error` | cómo: `claim_token` inválido → `{"status":"desconocido"}` (idempotente); fallo → reintento con `scheduled_at = now + (5|15|45) min`; 4º intento → `fallido` | a quién: BD | condiciones: fallo definitivo → notifica al ejecutivo y frena la cuenta a los 5 fallos duros seguidos (`HARD_FAILURE_LIMIT`).
- `document_pdf(document_id, claim_token)` → hace: sirve el PDF adjunto | envía: `application/pdf` | recibe: `claim_token` | cómo: exige un `OutboundMessage` con ese `document_id`, token y estado `enviando` | a quién: n8n | condiciones: 404 en otro caso.

## C3. Invitaciones por lotes (automáticas y manuales) (AF-04)

**Debe tener (docs):** Lote de 8–12, separación aleatoria 20–40 min, ventana 08:30–18:00 (lun–sáb), tope diario y calentamiento de la cuenta. Elegibles: `prospecto`, correo válido, `do_not_contact=false`, fuera de `suppression_list`, sin oportunidad, sin actividad y sin invitación previa. Automático en cada `tick` tras `invitations.wait_hours` (24) con `idempotency_key = invitacion:{empresa}`; manual por «Invitar» sobre una selección informando motivos. Con envío exitoso → `companies.invited_at` («invitada»).

**Implementado (evidencia):** `backend/app/modules/outbound/invitations.py`:
- `ineligibility_reason()` cubre todos los motivos: `no_elegible` (status ≠ prospecto), `do_not_contact`, `ya_invitada` (por `invited_at` o mensaje previo), `con_oportunidad`, `con_actividad`, `sin_correo`, `excluida` (email/dominio en `suppression_list`).
- `enqueue_invitation()` → `outbound_service.enqueue(kind='invitacion', idempotency_key=f'invitacion:{company.id}', scheduled_at=_schedule_window(index))`.
- `_schedule_window()` → `now + randint(20,40) * index` minutos (`invitations.sending.interval_minutes`, por defecto [20,40]).
- Manual: `invite_companies()` («Invitar» de §4.2 → `POST /v1/exec/companies/invite`) devuelve `{invitadas, omitidas:[{company_id, motivo}]}`.
- Automática: `schedule_automatic()` (llamada desde `tick`) solo con `invitations.mode = automatico`, lote `invitations.sending.batch` (por defecto [8,12] → máx. 12) y espera `invitations.wait_hours` (24) desde `companies.created_at`.
- Plantilla: `_invitation_template()` exige plantilla `kind='invitacion'` **publicada** (`activa`); `_render_invitation()` renderiza `subject` y cuerpo en texto plano con `templating.render_string` y añade la frase de baja (`legal.texts.frase_baja_invitaciones`, por defecto «Si no desea recibir más información, responda con la palabra NO ENVIAR.»).
- Envío: `dispatch_outbound` (texto plano, sin adjuntos); éxito → `companies.invited_at` (`_on_delivered`).

**Falta:**
- **Ventana 08:30–18:00**: no hay ninguna comprobación de horario al programar/enviar invitaciones (solo el cron general 8–19 de n8n y `automation.window`).
- **Calentamiento de la cuenta**: solo existe el campo `warmup_started_at` en `backend/app/modules/settings/models.py:38`; no hay lógica de calentamiento (ramp-up de volumen) en `outbound/`.

**Errores detectados:** `_schedule_window` multiplica el intervalo por el índice (`interval * index`), por lo que la separación entre el 1º y el 2º es de `interval*1` pero entre el 1º y el 3º es `interval*2` (acumulativo, no aleatorio por par); con lote de 12 el último puede quedar a 8 horas, más allá de la ventana documentada.

**Detalle funcional:**
- `invite_companies(user, company_ids)` → hace: invita la selección | envía: `outbound_service.enqueue` por cada elegible + `notify_outbound_ready` | recibe: lista de ids | cómo: `scope.get_company` descarta las ajenas (`fuera_de_cartera`) | a quién: API → n8n | condiciones: `Reply-To` = correo público del ejecutivo (`_executive_of`); sin plantilla publicada → `ProblemError(422, 'template_not_published')`.
- `schedule_automatic(limit)` → hace: invitación automática del tick | envía: encola hasta `max_batch` | recibe: — | cómo: candidatas `prospecto`, `do_not_contact=false`, `invited_at IS NULL`, `created_at <= now-24h` | a quién: n8n (vía cola) | condiciones: `idempotency_key='invitacion:{empresa}'` impide duplicados.

## C4. Tick de expiración y alertas (`POST /v1/internal/tick`, cada 5 min) (AF-02)

**Debe tener (docs):** Liberar bloqueos vencidos (evento `expiracion`, N1 si hay plantilla publicada y correo, notifica al ejecutivo); alerta «Stand por expirar» (minuto 20, una sola vez, a ejecutivo y administrador); alerta «Lead sin primer contacto» (4 h laborales, a ejecutivo y administrador); invitaciones automáticas; reposición de mensajes `enviando` sin resultado a los 10 min; salud (latido n8n, cola, cuentas de envío, proveedores de IA → alerta de sistema con dedup por día, `health: ok|error`).

**Implementado (evidencia):** `backend/app/modules/internal/router.py` → `tick()` ejecuta, en orden: `stands_service.release_expired_holds`, `_alert_expiring_holds` (`EXPIRING_ALERT_MINUTES = 20`), `_alert_leads_without_first_contact`, `invitations_service.schedule_automatic`, `_requeue_stale_claims` (`STALE_CLAIM_MINUTES = 10`), `_check_automation_health`; registra todo en `automation_runs` y devuelve `{released, alerts, invitations_scheduled, requeued, health}`. Workflow `n8n/workflows/tick.json` (cron `*/5 8-19 * * 1-6`) → `POST /v1/internal/tick`.
- Liberación de bloqueos: `backend/app/modules/stands/service.py:561` `release_expired_holds` → stand `bloqueado_temporal` con `hold_expires_at <= now` pasa a Disponible, limpia `hold_expires_at`/`held_by_lead_id`, escribe `stand_events` (motivo `expiracion`), `enqueue_n1(...)` y `_notify_executive(..., 'bloqueo_expirado')`. La corrección no depende de n8n (`stands/service.py` expone el stand como Disponible en lectura).
- «Stand por expirar»: `notify_user(executivo)` + `notify_admins` con `dedup_key = f'bloqueo_por_expirar:{lead.id}:{stand.id}'` (una sola vez por bloqueo).
- «Lead sin primer contacto»: umbral `alerts.new_lead_hours` (4) en **horas laborales** (`business_hours.add_business_hours` sobre `business.hours`/`business.timezone` de Configuración) y `dedup_key = f'lead_sin_primer_contacto:{lead.id}'` → ejecutivo y administrador.
- Salud: `backend/app/modules/internal/service.py:52` `automation_health` (latido `automation_runs` con tolerancias `HEARTBEAT_TOLERANCE_MINUTES`/`HEARTBEAT_MAX_AGE_HOURS`, atraso de cola, cuentas de envío, proveedores de IA) → alertas `alerta_sistema` con `dedup_key = f'salud:{check}:{fecha}'`.

**Falta:** Nada de la tabla de AF-02 `tick`. (La limpieza de tokens/sesiones y la alerta «Sin actividad» son de `daily`, ver C6.)

**Errores detectados:** Ninguno funcional. Detalle: `_alert_leads_without_first_contact` filtra por `last_activity_at` (no por `created_at`) como referencia de las 4 h; si un lead se crea sin `last_activity_at` (o con `NULL`) quedaría fuera del candidato (el superconjunto usa `last_activity_at <= now - 4h`).

**Detalle funcional:**
- `tick()` → hace: ejecuta todas las tareas programadas | envía: respuestas de conteo | recibe: — | cómo: llamada única de n8n; la API decide, deduplica y registra | a quién: BD + notificaciones | condiciones: idempotente (dedup por clave); sin n8n, la lectura de stands ya muestra Disponibles y `tick` solo persiste.
- `release_expired_holds(db)` → hace: libera bloqueos vencidos | envía: N1 (`enqueue_n1`) y notificación de panel al ejecutivo | recibe: — | cómo: `SELECT … FOR UPDATE SKIP LOCKED` sobre los stands vencidos (`stands/service.py:566-571`), ordenados por id | a quién: cliente anterior + ejecutivo | condiciones: N1 solo con plantilla `nutricion` publicada, correo válido y sin exclusión (doble barrera); si el stand ya está Reservado no hace nada.
- `_requeue_stale_claims()` → hace: recupera mensajes huérfanos | envía: `UPDATE ... SET status='en_cola'` | recibe: — | cómo: `enviando` con `claimed_at <= now-10min` | a quién: BD | condiciones: limpia `claim_token`.

## C5. Correo N1 (nutrición por expiración)

**Debe tener (docs):** Al expirar un bloqueo se encola N1 una sola vez (`N1:{lead}:{stand}`) cuando exista plantilla publicada de Fase 3, el contacto tenga correo y no esté en exclusión; plantilla §5.5 (texto plano).

**Implementado (evidencia):** `backend/app/modules/stands/service.py:164` `enqueue_n1(db, lead, stand)`:
- `idempotency_key = f'N1:{lead.id}:{stand.id}'` (una sola vez).
- Exige plantilla `kind='nutricion'` con `status='activa'` (`_template`… línea 193); sin plantilla no hay correo (Fase 3).
- `kind='nutricion'` en `outbound_messages`, render de la plantilla (§5.5) con las variables permitidas (`_render_n1`…, línea 230).
- Se invoca desde `release_expired_holds` (tick) y desde la toma de un bloqueo vencido por una nueva solicitud (`stands/service.py:328` y `644`) → cumple el criterio AF-01 «el titular anterior recibe N1 una sola vez».

**Falta:** Nada (depende de que exista una plantilla `nutricion` publicada en el entorno).

**Errores detectados:** Ninguno. `enqueue_n1` sí comprueba antes de encolar: destinatario con correo, `SuppressionList` (email) y plantilla `nutricion` publicada; además `claim()` vuelve a aplicar exclusión y `do_not_contact` en el momento de entregar (doble barrera).

**Detalle funcional:**
- `enqueue_n1(db, lead, stand)` → hace: encola la N1 | envía: `outbound_service.enqueue(kind='nutricion', …)` | recibe: lead y stand expirado | cómo: plantilla publicada + `data_snapshot` de variables | a quién: contacto del titular anterior | condiciones: sin plantilla publicada o sin correo, no se encola nada.

## C6. `daily` / respaldos (AF-02 tardío + AF-11)

**Debe tener (docs):** Workflow `daily` (08:00, lun–sáb) → `POST /v1/internal/daily` con: alerta «Sin actividad» (oportunidad abierta o reserva sin actividad > `alerts.inactive_days` (7), a ejecutivo y administrador, sin liberar la reserva), respaldo (alerta de sistema si el último tiene > 26 h) y limpieza (tokens vencidos, enlaces firmados, sesiones de chat). AF-11: GitHub Actions con `pg_dump` diario cifrado a R2 (retención 14–30 días), prueba mensual de restauración y cron-job.org sobre `GET /health/automation`.

**Implementado (evidencia):** **Ninguno de estos puntos está implementado.**
- `backend/app/modules/internal/router.py:255-258`: `@router.post("/daily", status_code=501)` → `{"detail": "not_implemented"}`.
- `n8n/workflows/`: **no existe `daily.json`** (`n8n/README.md`: «5 (aún no exportado)»).
- No hay carpeta `.github/workflows/` ni scripts de `pg_dump` en `backend/scripts/` (verificado: `ls .github` → no existe).
- `GET /health/automation`: existe la comprobación de salud (`backend/app/core/health.py` + `internal_service.automation_health`), pero no hay evidencia de la monitorización externa (cron-job.org) ni de la prueba mensual de restauración.
- La sección «Respaldos» de Configuración es informativa (§4.6 lo declara hasta Fase 5).

**Falta:** Todo: workflow `daily`, endpoint funcional (alerta «Sin actividad», antigüedad del respaldo, limpieza), pipeline de respaldo (`pg_dump` → cifrado → R2, retención), prueba mensual de restauración y monitorización externa del 503.

**Errores detectados:** El endpoint `daily` responde **501** con clave válida: cualquier workflow futuro que lo llame recibirá error y el Error Trigger de n8n generaría alertas de sistema espurias. No hay alerta de sistema ante el atraso del respaldo (porque no hay respaldo).

**Detalle funcional:**
- `daily()` → hace: **nada** | envía: — | recibe: — | cómo: devuelve 501 `not_implemented` | a quién: n8n | condiciones: no registra `automation_runs` (ni siquiera latido).

## C7. Alertas de sistema (`error_notify`) (§3 n8n)

**Debe tener (docs):** Workflow `error_notify` con Error Trigger → `POST /v1/internal/alerts/system`; alerta de sistema por cada falla con dedup.

**Implementado (evidencia):** `n8n/workflows/error_notify.json` («Error de workflow» → «Registrar alerta en la API» → `POST /v1/internal/alerts/system`). Backend: `internal/router.py` → `system_alert({workflow, message})` → `notify_admins(kind='alerta_sistema', payload={workflow, message}, dedup_key=f'alerta_sistema:{workflow}:{message}')` + fila en `automation_runs` (`error_notify`).

**Falta:** Nada. (La dedup es por mensaje exacto; el doc pide dedup por día para las alertas de salud — esa sí la hace `_check_automation_health` con `salud:{check}:{fecha}`.)

**Errores detectados:** Ninguno funcional. Matiz: `dedup_key` con el mensaje completo hace que dos fallos idénticos en días distintos **no** generen segunda alerta (no hay sufijo de fecha); puede silenciar recurrencias.

**Detalle funcional:**
- `system_alert(body)` → hace: registra alerta de sistema | envía: notificación de panel a los administradores | recibe: `{workflow, message}` | cómo: `X-Internal-Key` + `notify_admins` | a quién: solo administradores (no llega al ejecutivo) | condiciones: `dedup_key` evita duplicados idénticos.

## C8. Reglas comunes de n8n y cumplimiento transversal (§3.1)

**Debe tener (docs):** Solo HTTP hacia `/v1/internal`; ventana operativa lun–sáb 08:00–20:00 (La Paz); timeout 90 s y 3 reintentos con 30 s de pausa en cada nodo HTTP; `FOR UPDATE SKIP LOCKED`/`claim_token`/`idempotency_key`; máximo 5 min por ejecución; latido en `automation_runs`; purga `EXECUTIONS_DATA_PRUNE=true`/`EXECUTIONS_DATA_MAX_AGE=168`; zona horaria `America/La_Paz`.

**Implementado (evidencia):**
- Los 3 workflows usan `{{ $env.API_BASE_URL }}/v1/internal/...` con `genericCredentialType` (clave interna) y `dispatch_outbound` usa `headerAuth` en el webhook → cumple «solo HTTP hacia la API».
- Zona horaria y timeout/reintentos: definidos en el JSON de n8n (no inspeccionados campo a campo en esta validación; no se verificó `America/La_Paz` ni los 90 s/3 intentos).
- Concurrencia segura en API: `FOR UPDATE SKIP LOCKED` (`claim`, `release_expired_holds`), `claim_token` (result/pdf), `idempotency_key` (enqueue de constancia, invitación, N1, password-reset).
- Latido: `_record()` en cada ruta interna → `automation_runs`; `automation_health` lo consume (tolerancias y ventana operativa `inside_operational_window`, por defecto lun–sáb 08:00–20:00).

**Falta:** Verificación explícita (fuera del alcance de esta lectura) de: zona horaria `America/La_Paz` en cada workflow, timeout 90 s / 3 reintentos / 30 s, límite de 5 min por ejecución y las variables `EXECUTIONS_DATA_PRUNE`/`EXECUTIONS_DATA_MAX_AGE` (deben estar en el despliegue de n8n, `docs/08`).

**Errores detectados:** El cron de `dispatch_outbound` (`* 8-19 * * 1-6`) y el de `tick` (`*/5 8-19 * * 1-6`) terminan a las 19:59, mientras la ventana operativa documentada llega a las 20:00 (ver C2).

**Detalle funcional:**
- `_record(db, workflow, processed, detail)` → hace: latido | envía: fila `AutomationRun(workflow, status='ok', processed, detail)` | recibe: conteos | cómo: commit en cada llamada interna | a quién: BD | condiciones: `automation_health` marca `n8n_heartbeat` si no hay ejecuciones, la última tiene > 30 min con la ventana abierta o > 26 h a cualquier hora.

---

# D) RESUMEN DE TOP BRECHAS

1. **`daily` no existe (todo el flujo):** `POST /v1/internal/daily` devuelve 501 y falta `n8n/workflows/daily.json` → sin alerta «Sin actividad» (7 días), sin comprobación de antigüedad del respaldo y sin limpieza programada.
2. **Respaldos (AF-11) sin implementar:** no hay `.github/workflows`, `pg_dump`, cifrado a R2, retención ni prueba mensual de restauración.
3. **«Registrar venta» del ejecutivo incompleto (§4.3):** sin moneda, sin selección de stands/paquete, sin motivo al editar el monto y sin comprobante/contrato (el backend acepta `proof_key`/`contract_key` pero la UI no los envía y no hay carga de archivos).
4. **«Marcar No contactar» no está en la interfaz** aunque el endpoint existe para ejecutivo (`POST /v1/exec/companies/{id}/do-not-contact`); tampoco «Completar datos» como flujo ni el aviso «Posible duplicado enviado a revisión» para el ejecutivo (la cola de duplicados es solo admin, contradiciendo §4.6).
5. **«Mis reportes» no existe** (ocupación general, oportunidades por etapa, ventas, progreso, Exportar CSV) y tampoco el bloque «Hoy» del Inicio: la API devuelve `homeSummary.today` pero la UI no lo renderiza (solo las acciones vencidas).
6. **Falta «Reservar para un cliente» desde la ventana del stand** y los datos del cliente en stands propios (§4.3); hoy la reserva se hace solo desde la oportunidad.
7. **Correo de documentos ignora el campo «Asunto» de la plantilla:** `send_document` compone siempre `«{tipo} {código} — {evento}»` pese a que `TemplateVersion.subject` existe y se renderiza en la vista previa (§4.6).
8. **Búsqueda global de la barra superior (§2) no implementada**; y en la campana, la notificación `alerta_sistema` navega a la pestaña `envios`, inexistente para el ejecutivo.
9. **Invitaciones:** sin ventana 08:30–18:00 ni calentamiento de la cuenta; separación acumulativa `interval*index` puede programar envíos fuera de la ventana.
10. **Cron de envío hasta 19:59** (vs ventana 08:00–20:00) y `Reply-To` ausente en el correo de confirmación de la solicitud (AF-01).



---
---

# 4 · CALIDAD DE CÓDIGO — Flujo, huecos y duplicaciones

> Revisión transversal complementaria a la validación funcional.

# Notas de revisión de calidad de código (flujo, huecos, duplicaciones)

Revisión complementaria a la validación funcional por rol. Por pasos.

## Paso 1 — Núcleo compartido y cableado (`main.py`, `core/`, `lib/api.ts`)

### Cableado de routers (OK)
- Los 19 `admin_router`, 10 `exec_router` y 5 `public_router` definidos en `app/modules/*/router.py` están **todos montados** en `main.py`. No hay routers definidos sin montar ni montados sin definir. Sin huecos de cableado.
- Manejadores de error uniformes: `ProblemError`, `HTTPException`, `StarletteHTTPException`, `RequestValidationError` → `application/problem+json`. Correcto y consistente con `docs/04` §6.
- CORS restrictivo (allow_origins desde settings, credenciales, headers acotados). OK.

### Permisos / scope (`core/scope.py`, `core/deps.py`) (OK, con observaciones)
- `scope.py` centraliza el filtrado por propietario (admin ve todo; ejecutivo solo lo propio). Buen patrón, un solo punto.
- `require_roles` autoriza con `user.role` de la **BD** (no el `role` del JWT), por lo que un cambio de rol surte efecto sin esperar a que expire el token. Correcto (más fresco).
- **Observación menor:** `decode_access_token` exige el claim `role` en el token pero nunca se usa para autorizar (se usa el de BD). Es ruido, no un bug.

### Duplicación de lógica (RIESGO MEDIO)
1. **Generación de código de lead `EMC-{id:05d}` duplicada.**
   - `leads/service.py` (~L88-99): `Lead(code="EMC-00000")` + `flush()` + `lead.code = f"EMC-{lead.id:05d}"`.
   - `reservations/service.py` (~L103-114): mismo patrón exacto para la venta directa.
   - Impacto: lógica repetida en dos lugares; si cambia el formato hay que tocar ambos. Recomendación: extraer a un helper (`next_lead_code(db)` o similar) en `companies/repository.py` o un `codes.py`.
2. **Normalización de teléfonos en 4 lugares con reglas distintas (RIESGO MEDIO/ALTO).**
   - `companies/repository.py: normalize_phone` → solo dígitos (`re.sub(r"\D","")`).
   - `leads/service.py: _whatsapp_e164` → `phonenumbers` a E.164 (valida).
   - `outbound/service.py: _phone_digits` → solo dígitos (duplica `normalize_phone`).
   - `outbound/suppression.py: normalize` → `strip().lower()` (para dominios, no teléfonos).
   - Impacto: la comparación de teléfonos para supresión/exclusión puede fallar si un valor entra como E.164 (+591...) y otro solo dígitos. Debe definirse UNA canónica (E.164) y derivar los dígitos desde ahí.

### Núcleo de seguridad (`core/security.py`, `core/public_guard.py`) (OK)
- Argon2id para contraseñas, HS256 para acceso, refresh rotativo con hash SHA-256. Correcto.
- `public_guard`: Turnstile (opcional en local si no hay secret), honeypot, rate-limit por ventana deslizante en memoria (documentado: API mono-instancia). Correcto para el alcance; **limitación**: si algún día hay >1 worker/instancia, el rate-limit deja de ser global (usar Redis). Anotar como riesgo de escalado, no bug actual.

## Paso 2 — Cruce backend ↔ frontend (huecos de cableado / endpoints huérfanos)

### Sin componentes frontend huérfanos (OK)
- Todos los `.tsx` de `components/` están importados/usados. No hay componentes muertos.

### Endpoints backend con 0 referencias en el frontend (API sin UI — huecos)
- `POST /v1/admin/assignment/redistribute` (reasignar cartera equitativa) → sin UI (la UI usa `/companies/bulk-reassign`, que es distinto).
- `POST .../leads/{id}/first-contact` («Contacté por WhatsApp») → sin UI.
- `.../do-not-contact` («Marcar No contactar») → sin UI.
- `POST /v1/admin/stands/bulk-price` («Ajustar precio masivo») → sin UI.
- Confirma hallazgos del informe de admin: varias acciones documentadas tienen backend listo pero sin botón/ventana.

### Duplicación (del Paso 1, confirmada)
- Código de lead `EMC-{id:05d}` duplicado (leads/service.py + reservations/service.py).
- Normalización de teléfono en 4 lugares con reglas distintas (companies/repository, leads/service, outbound/service, outbound/suppression).
## Paso 3 — Modelos ↔ migraciones (alembic): OK
- Coherencia a nivel de tablas: las 36 tablas de `models.py` existen en las migraciones (0001–0009). Las 4 que el primer grep marcó (`users`, `refresh_tokens`, `idempotency_keys`, `password_reset_tokens`) sí se crean, con `create_table(` multilínea.
- Cadena de migraciones **lineal** `0001 → … → 0009`, una sola cabeza, sin ramas ni revisiones huérfanas.
- Sin tablas de migración sin modelo ni modelos sin migración. OK.

## Paso 4 — Frontend (mantenibilidad/duplicación): sin hallazgos estructurales graves
- Sin componentes muertos (todos importados). Los patrones de modal/lista se repiten entre paneles (PanelApp + paneles específicos) pero sin bloque duplicado crítico detectado por grep; la duplicación más costosa ya está en backend (teléfonos, código de lead).
- Muchas llamadas se construyen dinámicamente (`` `${base}/…` ``), lo que dificulta el trazado estático; conviene centralizar en `lib/api.ts` funciones con nombre por recurso.

## Paso 5 — Transversales (auditoría/notificaciones): huecos de auditoría
- **Cobertura de auditoría desigual.** Escriben `audit_log` en service: assignment, companies, leads, outbound, reservations, stands, users (+ audit). Pero:
  - **`packages` → SIN auditoría en ningún lado** (router 0 refs, service 0). Crear/editar/activar/desactivar/eliminar paquetes no queda en el Historial (§0.7 exige Historial en cada ventana).
  - **`imports` → SIN auditoría en ningún lado.** Importar/confirmar empresas no queda registrado (§3.2).
  - `documents`, `templates`, `duplicates`, `settings` → la auditoría está en el **router** (no en service): OK, pero conviene moverla al service para no depender de cada endpoint.
- **Notificaciones** (`notify_admins`/`notify_user`) solo en: assignment, leads, outbound, stands, internal. Faltan avisos en acciones que los docs prometen (ej. resolución de duplicados «avisa al ejecutivo»).
- Transversal OK: errores `problem+json`, paginación por cursor, `scope` de permisos centralizado.

## Paso 6 — Automatización n8n ↔ internal (contratos): ALINEADO, con 1 flujo faltante
- Workflows n8n presentes: `tick.json`, `dispatch_outbound.json`, `error_notify.json`.
- **Contratos alineados** (URLs de n8n = router `internal`, todas bajo `X-Internal-Key`):
  - `POST /v1/internal/tick` (AF-02, cada 5 min): libera bloqueos vencidos + encola N1, alertas «stand por expirar» (min 20), «lead sin primer contacto», agenda invitaciones automáticas, reencola reclamos stale (10 min), salud de automatización. ✅
  - `POST /v1/internal/outbound/claim` + `POST /v1/internal/outbound/{id}/result` + `GET /v1/internal/documents/{id}/pdf` (AF-03): despacho de correos por lote (confirmación, constancia, invitaciones, N1) desde el correo de EMC; PDF limitado por `claim_token` vigente. ✅
  - `POST /v1/internal/alerts/system` (Error Trigger de n8n → notifica a admins). ✅
  - `GET /health/automation`. ✅
- **Flujo faltante:** `POST /v1/internal/daily` es stub (**501**) y **no hay workflow n8n `daily`**. Consecuencia: alertas «sin actividad (>7 días)» y «respaldo antiguo» nunca se generan; «Respaldos» queda informativo (Fase 5).
- Observación: confirmación/constancia/invitaciones/N1 no son workflows separados; se **encolan como `outbound_messages`** y `dispatch_outbound` las despacha por lotes. Coherente con AF-03.
