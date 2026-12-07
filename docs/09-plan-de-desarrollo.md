# Plan de desarrollo e implementación

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.4 · 3 de diciembre de 2026

## Principio

El frontend público ya existe en Astro. No se reconstruye: se reutilizan su estructura y diseño y se agregan solo los módulos faltantes. Todo es responsive; formularios y detalles se abren en ventanas flotantes (`03` §0).

---

## Stack definitivo

| Capa | Elección | Hosting / servicio |
|---|---|---|
| Sitio y paneles | Astro + TypeScript + Tailwind (solo paneles); islas React (sitio público conserva su CSS) | Hostinger Premium (con CDN) |
| Backend | Python 3.12, FastAPI, Pydantic v2 | Render Free (Docker, 512 MB RAM, 0,1 CPU) |
| Datos | PostgreSQL 16, SQLAlchemy 2.0 async, Alembic; `pg_trgm`, `unaccent`, `citext` | Neon Free (1 GB, no expira, SSL) |
| Autenticación | JWT corto + refresh rotativo en cookie httpOnly; Argon2id | Dentro de FastAPI |
| Automatización | n8n Community: envío de correo por SMTP y 3 programaciones; llama a `/v1/internal/*` | Northflank Sandbox (always-on, base propia). No va en Render Free: se duerme y bloquea el SMTP |
| IA | Router propio o LiteLLM sobre Gemini, Groq y OpenRouter; solo para el chat | Llamadas salientes desde FastAPI |
| PDF y plantillas | Jinja2 (sandbox) + WeasyPrint (Pango/Cairo en el Dockerfile) | Dentro del contenedor de FastAPI |
| Correo | SMTP de Hostinger (`smtp.hostinger.com:465`), buzón del dominio, enviado desde n8n; Mailpit en local | Incluido en el plan Premium (200 correos/hora) |
| Teléfonos | `phonenumbers` | FastAPI |
| Protección pública | Cloudflare Turnstile, honeypot, límite de tasa | FastAPI + frontend |
| Archivos | S3 compatible: Cloudflare R2 (10 GB gratis) | Cloudflare |
| Calidad | pytest, httpx, Ruff, mypy, pre-commit, GitHub Actions | GitHub Actions (2.000 min/mes) |
| Observabilidad | structlog JSON, Sentry Free, cron-job.org (vigilancia fuera de la ventana operativa) | Free tier |
| Contenedores | Docker (producción en Render); Docker Compose en local (`api`, `n8n`, `db`, `mailpit`) | — |

**Correo.** Todo envío sale por n8n desde el correo de EMC; la API arma el mensaje y n8n lo envía.
**WhatsApp.** Enlace `wa.me` al número del ejecutivo con mensaje y código de referencia; el sistema no ve la conversación.
**Documentos.** Layouts EXPOINCO en el repositorio; el administrador edita y publica plantillas (publicar = aprobar); los ejecutivos las usan sin aprobación. Tipos: constancia, invitación por correo, invitación comercial, propuesta, contrato y nutrición (`03` §6, `07`).

---

## 1. Plan por fases

Una fase a la vez; no se adelanta alcance de otra.

| Fase | Entregables | Criterio de salida |
|---|---|---|
| 0. Fundamentos | FastAPI, `render.yaml`, Neon, n8n en Northflank, esquema inicial, autenticación y roles | Login por rol; migraciones; `/v1/internal/*` rechaza sin clave |
| 1. Núcleo comercial | Migración de ajuste (`04`); usuarios y ejecutivos, ajustes, zonas, **administración de stands y paquetes**, regla de precio, máquina de estados con bloqueo atómico y servicio de liberación, venta directa, empresas y contactos, seguimiento por etapas, importación con duplicados, asignación equitativa, auditoría | 10 intentos simultáneos sobre un stand dan 1 éxito; permisos entre ejecutivos; 5 empresas importadas |
| 2. Sitio y panel del ejecutivo | Sitio conectado a la API (plano de 3 estados, paquetes, formulario flotante corto), constancia PDF, WhatsApp; panel del ejecutivo y del administrador con plano interactivo y ventanas flotantes; workflows `dispatch_outbound`, `tick`, `error_notify`  | 🟡 Implementación local ejecutable; correo probado en Mailpit. Falta probar con stand y ejecutivo asignado; falta SMTP real y despliegue |
| 3. Documentos e invitaciones | Plantillas EXPOINCO (publicar = aprobar), asistente «Nuevo documento» (precio, descuento, PDF, envío automático por correo), invitaciones automáticas o manuales, lista de exclusión, N1, panel Envíos | Invitación a las 5 empresas sin incidentes; un ejecutivo envía un documento de una plantilla publicada |
| 4. Chat | Preguntas frecuentes, agente de IA (router de 3 proveedores), panel Chat y FAQ | Evaluación revisada por el administrador; degradación sin IA verificada |
| 5. Reportes y endurecimiento | Dashboards, reportes CSV, workflow `daily`, seguridad, carga, restauración de respaldo, paso a LLM de pago | Lista de seguridad cerrada; carga objetivo sostenida |
| 6. Aceptación | Pruebas con el administrador y los 4 ejecutivos, capacitación, congelamiento | Aceptación firmada |

## 2. Criterios de aceptación (toda tarea)

- Estructura organizada y modular; código limpio, tipado y documentado.
- Sin código duplicado ni redundante.
- Pruebas funcionales de la tarea en verde.
- Documento afectado actualizado en la misma entrega.

## 3. Estado de las fases y verificación

| Fase | Estado | Verificación |
|---|---|---|
| 0. Fundamentos | ⚠️ Implementación local; despliegue no verificado | `tests/test_auth.py`, `tests/test_health.py`, `tests/test_internal.py`; faltan evidencias de Neon, Render y n8n desplegados |
| 1. Núcleo comercial | ✅ Implementada local; aceptación de negocio pendiente | Suite completa PostgreSQL: 77 pruebas aprobadas el 6 de diciembre de 2026; carga de prueba no equivale a aceptación del dueño |
| 2. Sitio y panel del ejecutivo | 🟡 Implementación local; aceptación pendiente | Sitio conectado (stands, paquetes, rubros y solicitud), constancia PDF firmada, `/panel/` con login por rol mediante correo y contraseña, sin cambio obligatorio al primer ingreso; paneles y tres workflows locales. Cierre de brechas en §11 (Configuración, Auditoría, campana, recuperación de contraseña, tablero/alertas, filtros y cuenta regresiva del sitio) |
| 3. Documentos e invitaciones | 🟡 Implementación local; aceptación pendiente | `tests/test_fase3_documentos.py` y `tests/test_fase3_invitaciones.py` (criterios AF-05 y AF-04, N1 con plantilla publicada y vista previa PDF); suite completa de 117 pruebas en verde. Falta la prueba con las 5 empresas del dueño, SMTP real y despliegue |

**Última ejecución registrada (5 de diciembre de 2026, antes de las pruebas
nuevas de Fase 2):** suite completa en verde sobre PostgreSQL 16 (70 pruebas,
migraciones de Alembic aplicadas al arrancar).
No se repitió en esta revisión: `python -m pytest` terminó con
`No module named pytest`. El build Astro sí terminó correctamente con `npm run build`.

Criterios de salida de Fase 1 cubiertos por pruebas:

| Criterio | Prueba |
|---|---|
| 10 intentos simultáneos sobre un stand dan 1 éxito | `test_diez_intentos_simultaneos_dan_un_exito` |
| Permisos entre ejecutivos | `tests/test_fase1_permisos.py` (4 casos negativos + admin) |
| 5 empresas importadas | `test_importa_cinco_empresas` |

**Defecto corregido en esa revisión.** `test_plantilla_de_importacion` exigía un
encabezado CSV (`legal_name,country`) que contradecía `docs/03` §3.2 (columnas:
empresa, rubro, nombre del contacto, cargo, correo, WhatsApp, teléfono, ciudad,
país). El código cumplía la especificación, así que se corrigió la prueba y se
endureció para que compruebe las 9 columnas en el orden documentado.

**Cómo se ejecuta la suite:** ver `docs/08` §10.

## 4. Reordenamiento de la arquitectura (5 de diciembre de 2026)

Se llevó el repositorio a la estructura de `docs/02` §1.4, que el código no
respetaba:

| Antes | Ahora |
|---|---|
| `app/` por capas: `api/ models/ schemas/ services/ repositories/` | `app/` = `main.py` + `core/` + `modules/` |
| Routers agrupados por rol en `api/admin/` y `api/exec/` | `modules/<dominio>/router.py` con `admin_router` y `exec_router`; `main.py` los monta por prefijo |
| `api/actions.py` con casos de uso (251 líneas) | Disuelto en `modules/<dominio>/service.py` |
| `api/serializers.py` (269 líneas) | Disuelto en `modules/<dominio>/schemas.py` |
| Servicios con nombres ajenos al dominio (`auth_service`, `users_admin`, `sales`) | `modules/auth/service.py`, `modules/users/service.py`, `modules/reservations/service.py` |
| `migrations/` (documentado) | `alembic/` (el directorio real; se corrigió el documento) |
| `n8n/` inexistente | `n8n/workflows/` + `n8n/README.md` |

**Sin cambio de comportamiento.** La superficie de la API se verificó contra la
definida en `docs/04` §6.3 y §6.4: las **89 rutas** (método + path) son idénticas
a las del código previo al reordenamiento. La suite completa se mantuvo en verde.

Dos notas de diseño, ambas ya reflejadas en `docs/02` §1.4:

1. El filtro de propietario sigue en `core/scope.py` y no se reimplementa por
   módulo: `docs/04` §5 pide **una única capa de repositorio** para ese filtro.
2. `repository.py` aparece en los módulos que tienen acceso a datos propio además
   de ese filtro (hoy `companies`); el resto de módulos son `router → service`.

## 5. Auditoría documental y funcional (6 de diciembre de 2026)

Se corrigió el estado inflado de Fase 0: que existan configuración y código de
despliegue no demuestra que Neon, Render y n8n estén desplegados ni operativos.
La prueba autenticada de `daily` se mantiene como 501 porque ese workflow es de
Fase 5; el comentario de `test_internal.py` ya no lo atribuye a una fase
incorrecta.

Avance de Fase 2 (6 de diciembre de 2026): el sitio consume stands y paquetes de
la API; el plano refresca disponibilidad y el formulario envía solicitudes con
idempotencia, honeypot, límite de tasa y Turnstile. La API genera la constancia
EXPOINCO bajo demanda y deja el correo en `outbound_messages`. Se añadió `/panel/`
con inicio de sesión, control de rol, cambio de contraseña y ventanas de detalle.
Los JSON `dispatch_outbound`, `tick` y `error_notify` ya están versionados sin
credenciales. Se eliminó `frontend/src/lib/plano.ts`, que duplicaba datos sin
consumidores.

La fase no se cierra todavía: falta importar y ejecutar los workflows en n8n,
verificar el envío SMTP real y completar pruebas funcionales. El panel comparte
el SVG del plano y abre detalles, pero aún no ofrece todas las operaciones de
gestión definidas en `docs/03`.

La ejecución de esta revisión fue `npm run build` (correcta),
`python -m compileall -q app tests` (correcta) y validación sintáctica de los
JSON de n8n (correcta). `python -m pytest` no se pudo ejecutar: falta pytest y el
Docker Engine requerido por la base PostgreSQL no está activo. No se afirma que
las 70 pruebas registradas anteriormente se hayan repetido.

## 6. Catálogo y prueba local (6 de diciembre de 2026)

Se levantó Docker Compose local con `db`, `api`, `n8n`, `mailpit` y `test-db`.
Las migraciones `0001`–`0005` se aplicaron al iniciar la API. La semilla local
creó las 52 posiciones oficiales del plano y los tres paquetes, además de un
administrador y cuatro ejecutivos de prueba. Es idempotente y no reemplaza
cambios existentes; las contraseñas iniciales sirven desde el primer ingreso y
no se exige un cambio obligatorio. El catálogo se puede editar desde el panel: stands (incluida su
ubicación del plano) y paquetes. Cada paquete se aplica a un stand individual
de 9 m², según la decisión del dueño.

Verificación local: `GET /health`, `GET /ready`, `/`, y `/panel/` respondieron
HTTP 200; la API devolvió 52 stands, 3 paquetes y 52 etiquetas de ubicación.
`npm run build`, `python -m compileall -q app tests scripts alembic`,
`docker compose --profile testing config --quiet` y `git diff --check`
terminaron correctamente. Suite PostgreSQL aislada: **77 aprobadas**.

La sección registra la línea base previa a completar el panel y activar los
workflows; el estado actualizado de Fase 2 está en §7. La fase 0 sigue pendiente
de despliegues externos y Fase 1 de aceptación comercial del dueño. SMTP real,
Neon, Render, Northflank, R2 y Hostinger no se han verificado.

## 7. Avance de Fase 2 y credencial local (6 de diciembre de 2026)

El panel ahora incluye cartera de empresas (crear/editar), oportunidades
(cambio de etapa y actividad), plano/inventario con edición administrativa,
paquetes, gestión del WhatsApp y perfil de los cuatro ejecutivos, y reservas
(reservar, registrar venta o liberar). La edición del WhatsApp valida formato
E.164; los ejecutivos de semilla quedan sin teléfono hasta que el administrador
complete los datos reales en la pestaña «Ejecutivos».

Se configuraron el propietario local de n8n, las credenciales locales para API,
webhook y Mailpit, y se importaron/activaron `dispatch_outbound`, `tick` y
`error_notify`. Se envió una solicitud pública local de prueba sin stands; su
correo llegó a Mailpit. Esto verifica el formulario, cola y despacho n8n a SMTP
local. Aún falta repetir el caso con stand seleccionado y ejecutivo asignado;
el usuario confirmó que agregará los WhatsApp reales desde el panel. La
credencial de correo real y la aceptación de producción siguen pendientes por
la preferencia de validar primero en local.

Acceso del panel local: `admin123@emc.com`. La contraseña inicial solicitada se
guardó fuera de Git en `.local-seed.env`; funciona como contraseña de acceso y no
se fuerza un cambio al primer ingreso.
No se registra el valor de la contraseña en este documento.

## 8. Avance de Fase 3 (7 de diciembre de 2026)

Se completa la implementación local de **Documentos e invitaciones** sobre lo ya
entregado en la «parte 1» (plantillas con publicar = aprobar, lista de exclusión y
topes de envío).

**Asistente «Nuevo documento» (`docs/06` AF-05).** `POST /v1/admin/documents` y
`POST /v1/exec/documents` generan un documento desde una plantilla **publicada**:
empresa y contacto (paso 1), plantilla (paso 2), bloques editados y líneas de stands
con paquete opcional, precio y descuento (paso 3) y render que exige una sola hoja
(paso 4). El ejecutivo solo trabaja con su cartera (`core/scope.py`) y su descuento
queda limitado por `discount.exec_max_pct`; el paquete reemplaza el precio del stand
(`docs/04` §1.8). Las reglas de bloques son las de `docs/07` §6: `block_locked`,
`block_unknown`, sintaxis `{% %}` rechazada, variables fuera de la lista blanca
rechazadas, cláusulas de contrato vacías → `template_incomplete` y desborde de hoja →
`document_overflow`. «Descargar PDF» renderiza bajo demanda; «Enviar por correo»
valida correo y lista de exclusión, deja un mensaje `documento` en `outbound_messages`
y avisa a n8n (`outbound-ready`); «Anular» (solo administrador) cancela los envíos
pendientes. Con el envío exitoso el documento pasa a `enviado` (auditoría
`documento_enviado`) y una propuesta lleva su lead a «Propuesta enviada».

**Plantillas para ejecutivos.** `GET /v1/exec/templates` devuelve solo las
publicadas con su versión vigente (cuerpo por bloques editable en el asistente) y
`POST /templates/{id}/preview` (admin y ejecutivo) renderiza con datos de ejemplo.

**Invitaciones (`docs/06` AF-04).** Manual: `POST /companies/invite` (admin y
ejecutivo, este solo de su cartera) encola las empresas elegibles y explica los
motivos de las omitidas (`sin_correo`, `excluida`, `ya_invitada`, `con_oportunidad`,
`con_actividad`, `no_contactar`, `no_elegible`, `fuera_de_cartera`). Automático: en
`tick`, con `invitations.mode = automatico`, las empresas con más de
`invitations.wait_hours` desde su registro se encolan respetando lote e intervalo de
`invitations.sending`. La plantilla `invitacion` publicada (texto plano) se renderiza
con las variables permitidas y siempre lleva la frase de baja; la clave es
`invitacion:{empresa}` (una sola invitación). Con el envío exitoso
`companies.invited_at` informa el seguimiento «invitada».

**N1 (`docs/06` AF-02).** El correo de liberación de bloqueo usa la plantilla
`nutricion` publicada renderizada con sus variables (`stand.codigo`, `saludo`,
`sitio.url`, `ejecutivo.*`); se encola una sola vez por bloqueo y solo si el contacto
tiene correo y no está en exclusión.

**Panel Envíos (`docs/03` §3.8).** Cola (`GET /outbound` con filtros y
«Cancelar envío»), exclusión, cuentas de envío (tope diario y «Enviar correo de
prueba») e invitaciones (modo, horas de espera, lote, intervalo y ventana). El panel
de documentos y el asistente están en ambos roles (`docs/03` §4.6).

**Cambios de modelo (migraciones 0007 y 0008).** `companies.created_at` y
`documents.created_at` (las horas de espera de AF-04 y la fecha del listado de
documentos los necesitaban; `docs/04` §1.3 y §1.4 actualizados) y
`sender_accounts.daily_cap` ahora admite `NULL` = sin tope diario (era la semántica
documentada en `docs/03` §3.8 y el modelo la soportaba, pero la columna no).

**Decisiones de esta entrega** (por confirmar con el dueño si cambian el criterio):

1. El PDF se genera bajo demanda: sin R2 configurado (`docs/08`) no se guarda archivo;
   el `data_snapshot` conserva los datos usados. La subida a R2 queda para el despliegue.
2. El correo de un documento lleva el asunto del campo «Asunto» de la plantilla o, si
   está vacío, «{tipo} {código} — {evento}»; el cuerpo es solo la línea de envío del
   documento y la firma de la organización, sin textos comerciales inventados.
3. La «opción de compra por stand» de `docs/03` §3.7.1 se implementa como el paquete
   opcional por stand (una línea = un stand + paquete opcional), igual que en «Registrar
   venta» (§4.3) y `lead_items`.
4. `document.page` (`letter`|`A4`, por defecto `letter`) entra en Configuración para
   que `pagina` de `docs/07` §5 tenga origen; se agregó a `docs/04` §1.1.
5. En `templates/layouts/expoinco/invitacion.html.j2` los textos fijos quedan como
   valores por defecto de los bloques de `docs/03` §5.7 (el diseño no cambia: sin
   bloques se ve exactamente igual que antes).

**Verificación.** Suite PostgreSQL 16 completa en verde (**116 pruebas**, incluye
`tests/test_fase3_documentos.py` y `tests/test_fase3_invitaciones.py` con los
criterios AF-05 y AF-04, y N1 con plantilla publicada). `npm run build` correcto,
`ruff check app tests` sin observaciones y `python -m compileall` correcto. El layout
`invitacion.html.j2` se verificó renderizando con y sin bloques editados: una hoja en
Carta y A4 en ambos casos (la comprobación completa de `design/render_test.py` exige
PyMuPDF, solo usado por esa herramienta de muestras).
Pendiente de la fase: prueba con las 5 empresas del dueño, SMTP real, y la revisión
de las decisiones anteriores.

## 9. Revisión previa a Fase 3 y avance del panel (7 de diciembre de 2026)

Al contrastar `frontend/src/components/PanelApp.tsx` y `docs/03`/`docs/05`, se
detectaron brechas de interfaz que el código de API ya cubría parcialmente. Se
incorporó una pestaña Importar con plantilla CSV, límite de 5 MB, vista previa
de filas válidas/duplicadas/con error, descarga de filas erróneas y confirmación
con asignación equitativa o a un ejecutivo. La cartera también puede exportarse
a CSV. Se actualizó el alcance documentado para distinguir estas funciones de
las pendientes.

Fase 2 **sigue incompleta**: faltan `.xlsx` y mapeo de columnas, vista tablero y
filtros avanzados de empresas, acción masiva «No contactar», crear empresa desde
la venta directa, dashboard/alertas completos, reportes, foto de perfil,
formularios completos de alta de stands/paquetes; la
venta directa y venta de reserva no adjuntan comprobante ni contrato (requiere
R2). El trabajo de esta entrega no cierra la fase.

La verificación de Fase 3 descubrió que el contexto Docker previo excluía
`templates/layouts/expoinco`, lo que provocaba `TemplateNotFound` al generar PDF.
Se cambió el build a contexto raíz en Docker Compose y Render y se configuró la
ruta `TEMPLATES_DIR`. También se añadió la migración 0007 para incluir `created_at`
en empresas/documentos y alinear nulabilidad de `organization_settings.value` y
`sender_accounts.daily_cap`, ausencias detectadas por Alembic. El panel ahora
incluye gestión de plantillas (crear borrador, versionar contenido, previsualizar
PDF y publicar/aprobar); la API impide publicar contratos sin cláusulas completas.
La vista previa de plantillas devuelve el MIME y bytes correspondientes (PDF o
JSON de correo), comprobado con una prueba HTTP que verifica `%PDF-`.

**Verificación del 7 de diciembre:** `npm run build` correcto; `python -m
compileall -q app tests scripts alembic` correcto; `alembic check` informa «No new
upgrade operations detected»; suite PostgreSQL sobre base aislada nueva, con
migraciones aplicadas y layouts incluidos, **117 pruebas aprobadas**. Docker
Compose y Render usan ahora el mismo contexto de build. Continúan pendientes las
funciones de Fase 2 listadas arriba y la aceptación SMTP/negocio/producción de
Fase 3.

## 10. Corrección de acceso y formulario público (7 de diciembre de 2026)

El panel muestra un único acceso por correo y contraseña y obtiene el rol de la
sesión; no solicita una selección de tipo de usuario. El arranque espera la
restauración de sesión antes de mostrar login. `restoreSession()` deduplica las
solicitudes durante remontajes de React para no rotar dos veces la cookie; los
fallos de red ofrecen reintento, y solo una sesión inválida lleva al login. La
cookie de refresco configura `SameSite`; Render usa `None` con `Secure`.

En Ejecutivos, solo administrador dispone de crear cuenta (incluida contraseña
inicial), editar nombre/correo/perfil, bloquear/desbloquear/desactivar y mostrar
una vez la contraseña restablecida. El ejecutivo ingresa con el correo y clave
que el administrador le entrega. El formulario público de solicitud ya estaba
implementado y montado en la página, pero no tenía un acceso directo en el
encabezado: se añadió «Solicitar información» para escritorio y móvil, además
de validación E.164 visible para WhatsApp. El plano y el botón flotante conservan
sus accesos al mismo formulario.

## 11. Cierre de brechas de Fase 2 (7 de diciembre de 2026)

Revisión lógica y de código de Fase 2 contra `docs/02`, `03`, `04`, `05` y `06`.
Se corrigieron los defectos encontrados y se cerraron las brechas acordadas con
el dueño (defectos, rutas faltantes, Configuración y Auditoría, sitio y pruebas).

**Defectos corregidos**

1. La lista de exclusión por **teléfono** nunca coincidía: la cláusula quedaba
   constreñida por `kind IN ('email','dominio')`. Ahora cada clase se compara
   contra su propio valor (`outbound.suppression_reason_for`).
2. **Freno de la cuenta de envío** (AF-03 paso 5): 5 fallos duros seguidos o
   tope diario de la cuenta → `pausada`, auditoría `sender_account_paused` y
   alerta `cuenta_envio_pausada` al administrador. El tope diario se cuenta por
   cuenta, no por toda la tabla.
3. **Aviso al ejecutivo** en el fallo definitivo de un envío (`envio_fallido`).
4. Tarea «**Salud**» de `tick` (AF-02): latido de n8n, atraso de la cola, cuentas
   de envío y proveedores de IA; alerta de sistema por cada falla y `health` real.
5. **Alertas al administrador** en «lead sin primer contacto» y «stand por
   expirar», además del ejecutivo (`docs/03` §3.1).
6. «Lead sin primer contacto» se mide en **horas laborales** (`business.hours` y
   `business.timezone`), no en horas de reloj (`core/business_hours.py`).
7. La carrera de **`Idempotency-Key`** devuelve la respuesta almacenada en vez
   de fallar con error de clave duplicada.
8. `_correo_confirmacion` usaba claves inexistentes de `org.profile`; ahora usa
   `legal_name` y los datos del evento, y respeta la leyenda de `legal.texts`.

**Rutas nuevas** (135 en total)

`GET/POST /v1/{admin,exec}/notifications[...]` (campana), `GET /v1/admin/dashboard`,
`GET /v1/admin/alerts`, `GET /v1/exec/home`, `GET /health/automation`,
`POST /v1/auth/password/forgot`, `POST /v1/auth/password/reset` y
`PATCH /v1/admin/rubros/{id}`. Migración `0008` (`password_reset_tokens`) y
`password_reset_tokens` añadido al truncado de pruebas.

**Interfaz**: secciones «Configuración» y «Auditoría», campana de notificaciones,
«Avance de meta» y «Alertas del sistema» en Inicio, recuperación de contraseña
en el acceso, filtros de zona y tipo en el plano público, cuenta regresiva del
bloqueo, datos completos del ejecutivo en la confirmación y aviso cuando un stand
elegido deja de estar disponible.

**Pruebas añadidas** en `backend/tests/test_fase2_cierre_brechas.py`: exclusión
por teléfono y por correo, freno de la cuenta con cinco fallos, aviso al
ejecutivo, salud del `tick`, alerta de lead sin primer contacto al administrador,
propiedad de las notificaciones, tablero/alertas/inicio, `/health/automation`,
recuperación y restablecimiento de contraseña, edición de rubros y solicitud
idempotente.

**Verificación de esta entrega**: `python -m compileall` sobre `app`, `tests`,
`scripts` y `alembic` correcto; inventario de rutas contrastado con `docs/04` §6
(135 rutas); JSON de n8n válidos. La suite **no se ejecutó**: el entorno de esta
revisión no tiene Docker Engine ni las dependencias de Python instaladas y se
pidió no instalar nada innecesario. Queda pendiente correr la suite sobre la base
de pruebas (`docs/08` §10) y `npm run build` del frontend.

**Decisiones de esta entrega (por confirmar con el dueño si cambian el criterio)**

1. **Freno por tope diario**: al superar `daily_cap`, la cuenta queda `pausada`
   hasta que el administrador la reactive (texto literal de `docs/06` AF-03
   paso 5). Si se prefiere reanudar sola al día siguiente, es un cambio menor.
2. **Calendario** `business.hours` con la misma forma que `automation.window`:
   `{"days": "lun-vie", "from": "08:00", "to": "18:00"}`. Vacío = sin restricción.
3. `GET /health/automation` consulta la base (el latido vive en
   `automation_runs`); la regla «fuera de la ventana no se consulta la base» se
   aplica a los workflows de n8n, no a este punto de vigilancia.
4. Se añadió «Mi perfil» al menú del administrador, que la lista de `docs/03` §3
   no incluía, para que pueda cambiar su propia contraseña.
5. El «calentamiento» de la cuenta de envío (`warmup_started_at`) sigue sin regla
   de negocio definida: se muestra en el panel, pero no cambia el tope de forma
   automática. Conviene definir la rampa antes de la Fase 5.
6. La sección «Respaldos» de Configuración es informativa: el estado del
   respaldo se publica con el workflow `daily` (Fase 5).
