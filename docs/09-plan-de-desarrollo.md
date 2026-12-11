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
| 4. Chat | Preguntas frecuentes, agente de IA (router de 3 proveedores), panel Chat y FAQ | Transcripciones revisadas por el administrador; degradación sin IA verificada |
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
| 3. Documentos e invitaciones | ✅ Implementación local completa; aceptación de correo pendiente | Suite completa PostgreSQL en verde; flujos AF-04/AF-05, plantillas EXPOINCO, PDF, invitación, N1 y panel Envíos. Pendientes: conectar/importar n8n local con Mailpit y probar extremo a extremo; prueba del dueño con 5 empresas, SMTP real y despliegue autorizado |
| 4. Chat | 🟡 Iniciada; validada localmente | Suite completa PostgreSQL en verde; AF-06, FAQ, proveedores IA, defensa de entrada/salida, panel y widget público montado. Pendientes: claves reales de proveedores y aceptación del administrador |
| 5. Reportes y endurecimiento | 🟡 Iniciada (9 de diciembre de 2026) | Reportes y «Mis reportes» con CSV (§17); `daily` implementado y workflow versionado. Sin respaldos automáticos por decisión del dueño; pendiente definir el respaldo manual desde el panel |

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

## 12. Revisión de Fase 4 (8 de diciembre de 2026)

Auditoría de la Fase 4 (chat, preguntas frecuentes y router de IA) contra
`docs/03` §1.4 y §3.10, `docs/04` §7 y §8 y `docs/06` AF-06. Alcance verificado:
`app/modules/chat/`, `app/modules/faq/`, `app/modules/llm_router/`,
`tests/test_fase4_chat.py`, `frontend/src/components/ChatWidget.tsx` y
`ChatFaqPanel.tsx`. La superficie de rutas coincide con `docs/04` §6.3 (6 de
chat, 5 de FAQ y 3 de proveedores de IA) y el modelo con §1.5.

### Defectos corregidos

1. **Roles inválidos en el prompt.** La historia de la conversación se enviaba
   con los roles internos `usuario`/`asistente`, que la API del proveedor no
   acepta: con historia real, la llamada al modelo fallaba. Ahora se mapean a
   `user`/`assistant` (`chat/service.py`, `LLM_ROLES`).
2. **Mensaje del visitante duplicado en el prompt.** El mensaje se agregaba a la
   sesión antes de consultar el historial; el autoflush lo incluía en la historia
   y además se agregaba como mensaje actual. El mensaje ahora se persiste después
   de construir el prompt.
3. **Estado público duplicado e inconsistente.** `chat/tools.py` reimplementaba
   `public_status` y no consideraba los bloqueos vencidos: el chat publicaba
   «Reservado» donde el sitio público ya mostraba «Disponible». La única fuente es
   `stands/service.py: public_display_status` (3 estados, `docs/03` §0), usada por
   el plano público y por las herramientas del chat.
4. **Falta de defensa ante inyección y filtrado de salida** (`docs/04` §8).
   Nuevo `app/modules/chat/guard.py`: los mensajes que intentan sobrescribir las
   instrucciones o extraer el prompt del sistema no consultan al modelo y
   responden con texto fijo; las respuestas del modelo con patrones de
   credenciales o fragmentos de las instrucciones se reemplazan por el mismo
   texto fijo. Verificado con casos positivos y negativos.

### Mejoras menores

- `faq/router.py` reutiliza `faq_service.get_or_404` en lugar de repetir la
  búsqueda y el error 404.
- `llm_router/service.py`: al rehabilitar un proveedor se limpia el estado
  «deshabilitado».

### Pruebas

Se agregaron a `tests/test_fase4_chat.py`: roles válidos y mensaje sin duplicar,
rechazo de inyección sin llamar al modelo, filtrado de salida con credenciales y
estados públicos con bloqueo vencido. La lógica de `guard.py` (sin dependencias)
se ejecutó y validó en esta revisión (9 inyecciones detectadas y 7 consultas
legítimas sin bloquear; 7 salidas con credenciales filtradas y 6 respuestas
correctas sin bloquear). La suite
completa **no se ejecutó** en esta revisión (sin entorno de dependencias; regla
del dueño de no instalar nada): queda pendiente `python -m pytest` sobre la base
de pruebas (`docs/08` §10).

### Duplicados detectados fuera de Fase 4 (pendientes de decisión)

Barrido estático por AST sobre todo el backend: 19 grupos de funciones con
cuerpos idénticos, todos en módulos de fases anteriores. **Resueltos en la
limpieza de §13.**

### Criterio de revisión

La revisión de Fase 4 consiste en que el administrador consulte las
transcripciones desde «Chat y FAQ» y valide las respuestas del asistente
(`docs/03` §3.10). No se agrega un mecanismo de puntuación por respuesta porque
no está definido en el alcance aprobado.

## 13. Limpieza de duplicados y errores (8 de diciembre de 2026)

Se eliminaron los 19 grupos de duplicados detectados en §12 y se corrigieron
errores asociados. La superficie de la API no cambió: **146 rutas antes y
después, con los mismos roles por ruta** (verificado automáticamente contra
`git HEAD`), `python -m compileall` correcto y 0 imports rotos o sin uso.

### Reloj único

- Nuevo `app/core/clock.py` con `utc_now()`: reemplaza las 13 copias de
  `_now()`/`now()` y las llamadas sueltas a `datetime.now(UTC)` en todo `app/`.
- Se eliminó `_now_iso()` de `leads/service.py` y las `_now()` muertas de
  `companies/repository.py` y `duplicates/service.py` (definidas y nunca usadas).
- Se normalizaron los imports de `datetime`/`UTC`/`timedelta` según uso real.

### Handlers compartidos entre superficies

En `companies`, `documents`, `leads`, `notifications` y `reservations` las rutas
de las dos superficies (administrador y ejecutivo) tenían un handler duplicado
por superficie. Ahora cada ruta tiene **un único handler** registrado en ambos
routers con decoradores apilados, y el rol se exige en el decorador de cada
superficie con `dependencies=[Depends(require_roles(...))]`, conservando
exactamente los permisos de `docs/04` §5. También se quitaron imports redundantes
(`from app.core import scope` local en `reservations`, helpers redundantes en
`notifications`).

Los demás módulos conservan el estilo `user: User = AdminUser`; los cinco
módulos refactorizados declaran el rol en el decorador porque su handler es
único. Cualquier estilo se puede unificar después sin cambio de comportamiento.

### Verificación de esta limpieza

| Comprobación | Resultado |
|---|---|
| Sintaxis (`compileall` sobre `app`, `tests`, `scripts`, `alembic`) | correcta |
| Imports internos rotos / sin uso | 0 |
| Cuerpos de función duplicados (barrido AST) | 0 grupos (antes 19) |
| Rutas (método + path + status) vs `git HEAD` | 146 idénticas |
| Roles por ruta vs `git HEAD` | idénticos |
| `guard.py` (inyección y filtrado, ejecutado en esta revisión) | 16 casos en verde |

Esta verificación de §13 fue reemplazada por la ejecución integral documentada
en §14.

## 14. Cierre local de Fase 3 e inicio de Fase 4 (8 de diciembre de 2026)

Se completó la implementación local de Fase 3 y se inició Fase 4. Se corrigieron
las pruebas de alertas para comprobar una entrega por destinatario (ejecutivo y
administrador), se autenticó la prueba de notificaciones con el ejecutivo
propietario, se habilitó explícitamente la IA en las pruebas que la usan y se
aisló la IP de la prueba de solicitud pública para evitar contaminación del
límite de tasa entre casos. El esquema de respuesta del chat ahora valida el
mismo tope de 600 caracteres que exige el prompt.

El widget de chat quedó integrado en la página pública. La revisión también
aclaró que la revisión de Fase 4 es manual por transcripción desde el panel; no
se añadió una puntuación de respuestas que no esté en el alcance aprobado.

### Verificación ejecutada

| Comprobación | Resultado |
|---|---|
| Suite PostgreSQL 16 (`docker compose --profile testing run --build --rm test-runner`) | 151 aprobadas; 178 warnings de dependencias y clave JWT de pruebas |
| Ruff (`ruff check --no-cache app tests`) | Correcto, sin hallazgos |
| `python -m compileall -q app tests` | Correcto; caché dirigida a `/tmp` por filesystem de solo lectura del runner |
| `npm run build` | Correcto; 2 páginas estáticas, incluido `/panel/` |

### Estado y aceptación pendiente

La implementación local de Fase 3 queda completa: las plantillas publicadas
generan PDF EXPOINCO y conservan snapshots; la API encola documentos e
invitaciones y los workflows de n8n están versionados. La suite valida la API y
sus reglas, pero no ejecuta n8n con Mailpit de extremo a extremo. Esa prueba
local debe realizarse al importar los workflows y configurar las credenciales
locales. El archivo PDF se genera bajo demanda; la persistencia en R2 se
habilitará al configurar el entorno de despliegue (`docs/06` AF-05 y `docs/08`).

No se ejecutó el envío extremo a extremo a Mailpit, envíos a las cinco empresas,
SMTP real ni despliegues. Para cerrar la aceptación de Fase 3 se requiere primero
probar localmente con Mailpit y luego contar con los datos y autorización del dueño.
La Fase 4 continúa abierta hasta revisar conversaciones con claves reales de
proveedores y obtener la aceptación del administrador.

## 15. Corrección de chat flotante y entorno IA (8 de diciembre de 2026)

La inspección visual encontró que `ChatWidget` estaba montado en `index.astro`,
pero `global.css` no tenía estilos para `.chat-widget`, `.chat-fab` ni
`.chat-panel`; por eso no aparecía como control flotante. Se añadieron estilos
responsive, accesibles y ubicados sobre el botón de WhatsApp. El build confirma
el botón en el HTML estático y sus reglas CSS en el paquete generado.

Se completaron `backend/.env.example` y el `.env.example` de la raíz. En Docker
Compose las claves privadas `GEMINI_API_KEY`, `GROQ_API_KEY` y
`OPENROUTER_API_KEY` se configuran en el `.env` de la raíz y se pasan solo a
FastAPI. La interfaz no recibe claves: en «Chat y FAQ → Proveedores de IA» se
activa el proveedor, se configura el modelo y se prueba la conexión. La UI
muestra solamente si la clave está cargada.

| Comprobación Fase 4 | Resultado |
|---|---|
| `tests/test_fase4_chat.py` | 12 aprobadas |
| Build Astro y contenido estático | Correcto; `/` contiene `chat-fab` y el CSS generado contiene los estilos del widget |
| `docker compose config -q` | Correcto |

Sin una clave real en el entorno el chat mantiene respuestas FAQ y el mensaje
de respaldo; la prueba de conexión IA requiere configurar una clave válida.

## 16. Revisión integral de flujos y recreación local (8 de diciembre de 2026)

La suite detectó y permitió corregir dos defectos del estado actual: el enlace
firmado de archivos no comprobaba que un ejecutivo fuera propietario del
adjunto; y el flujo de plantillas de correo rechazaba el formato histórico
`{"parrafos": [...]}` usado por las invitaciones. La descarga ahora valida la
cartera/avatar antes de firmar; el formato histórico se normaliza a texto plano
y las versiones nuevas se devuelven como texto.

| Comprobación | Resultado |
|---|---|
| Suite PostgreSQL 16 (`docker compose --profile testing run --build --rm test-runner`) | 153 aprobadas; 182 warnings de dependencias y clave JWT de pruebas |
| Ruff (`ruff check --no-cache app tests`) | Correcto, sin hallazgos |
| `npm run build` | Correcto; 2 páginas estáticas |
| Docker Compose `up -d --build --force-recreate` | API, PostgreSQL, Mailpit y n8n recreados; volúmenes persistentes conservados |
| API `/ready` y `/health/automation` | HTTP 200, estado `ok` |
| Migración de aplicación | Alembic `0010 (head)` |
| Catálogo luego del reinicio | API y PostgreSQL: 52 stands y 3 paquetes; datos de ejemplo: 1 administrador, 2 ejecutivos, 9 FAQ, 6 plantillas y 3 proveedores IA |

Esta revisión confirma el funcionamiento local de los flujos cubiertos por la
suite y la disponibilidad del stack después del reinicio. La aceptación
comercial con los cuatro ejecutivos, el envío a destinatarios reales y el
despliegue continúan pendientes.

## 17. Inicio de Fase 5 (9 de diciembre de 2026)

Alcance ajustado por el dueño: **la fase se concentra en las funcionalidades
comerciales** (reportes, dashboards, CSV y alertas comerciales). Los respaldos
automáticos se **omite**n por completo: no se implementa GitHub Actions con
`pg_dump`/R2, ni la alerta de «respaldo antiguo» de AF-02, ni la restauración
programada de AF-11. **El respaldo se realiza de manera manual desde el panel**
(administrador y ejecutivo): el dueño confirmó la opción de una descarga
propia de los datos comerciales en Excel, implementada más abajo.

**Implementado en esta entrega**

1. **`POST /v1/internal/daily`** (`docs/06` AF-02): alerta «Sin actividad»
   (oportunidad abierta o reserva sin actividad tras `alerts.inactive_days`,
   aviso al ejecutivo y al administrador, dedup `sin_actividad:{lead}:{fecha}`)
   y limpieza de tokens vencidos (`refresh_tokens`, `password_reset_tokens`) y
   sesiones de chat antiguas. Los enlaces firmados no se guardan (se emiten con
   vencimiento), así que no hay nada que purgar de ellos. La alerta de respaldo
   antiguo y `backup_age_hours` no existen (`docs/04` §6.5 actualizado).
2. **`n8n/workflows/daily.json`**: 08:00, lunes a sábado (`America/La_Paz`),
   timeout 90 s y 3 reintentos, latido en `automation_runs`. Los cuatro
   workflows quedan versionados (`n8n/README.md` actualizado).
3. **Reportes y «Mis reportes»** (`docs/03` §3.11 y §4.5) quedaron en el árbol
   con la verificación de flujos: ocupación por estado/zona/tipo, ventas con
   anticipos y desgloses por paquete, ejecutivo y rubro, embudo, origen de
   leads, desempeño por ejecutivo con tiempo de primer contacto y meta, filtros
   de fecha/ejecutivo/rubro/país y «Exportar CSV» por `toCsv`/`downloadBlob`.
4. **Respaldo manual** (`GET /v1/admin/backup` y `GET /v1/exec/backup`, módulo
   `app/modules/backup/`): libro de Excel con empresas, contactos, oportunidades,
   reservas y ventas; el ejecutivo descarga solo su cartera (`core/scope.py`,
   nuevo filtro `contacts`). Botón «Descargar respaldo» en Configuración →
   Respaldos (administrador) y en «Mis reportes» (ejecutivo).

**Pruebas** (`tests/test_internal.py`): `daily` responde 200 con la clave y 401
sin ella; la alerta «Sin actividad» se crea una sola vez por día y lead para el
ejecutivo y el administrador; la limpieza borra solo lo vencido/antiguo y no
genera alertas de sistema. (`tests/test_fase5_respaldo.py`): el administrador
descarga todo, el ejecutivo solo su cartera, el ejecutivo no alcanza el
respaldo del administrador y las rutas exigen sesión.

**Verificación de esta entrega:** `python -m compileall` sobre `app`, `tests`,
`scripts` y `alembic` correcto; `tools/audit/audit_py.py` sin hallazgos de
imports, funciones duplicadas ni rutas duplicadas; `daily.json` con sintaxis
JSON válida. **La suite no se ejecutó en esta revisión:** el entorno no tiene
Docker Engine, PostgreSQL de pruebas ni `pytest` instalados. Queda pendiente
correr `docker compose --profile testing run --rm test-runner` (`docs/08` §10).

**Decisiones y pendientes**

1. **Respaldos manuales desde el panel:** resuelto — descarga en Excel de los
   datos comerciales, con el ejecutivo limitado a su cartera (opción acordada
   con el dueño).
2. **Retención de conversaciones:** la limpieza de `daily` borra las sesiones de
   chat con más de **90 días** (`CHAT_RETENTION_DAYS`); el plazo se ajusta si el
   dueño prefiere conservar las transcripciones por más tiempo.
3. **Endurecimiento** (lista de seguridad de `docs/04` §8, prueba de carga de
   `docs/08` §8 y paso a LLM de pago): continúa en la fase, detrás de lo
   comercial, salvo que el dueño lo difiera.

**Funciones comerciales verificadas como ya implementadas** (se revisó el
código para no repetir trabajo, a petición del dueño): importación `.csv`/`.xlsx`
con mapeo de columnas (`imports`, `ImportCompaniesPanel`), vista tablero por
etapa y filtros en chips de Empresas, acciones masivas «Marcar No contactar» y
«Reasignar», venta directa con empresa existente o nueva (aviso de duplicados)
y formularios completos de alta de stands y paquetes. No se reimplementaron.

## 18. Sesión que no se mantenía en los paneles (9 de diciembre de 2026)

El dueño reportó que al recargar la página el panel volvía al login y que, con
el tiempo, también perdía la sesión. Revisión del flujo (access token de 15
minutos en la pestaña + refresh rotativo en cookie httpOnly):

### Defectos corregidos

1. **El refresco rechazado borraba la cookie del navegador**
   (`auth/router.py`). Al presentar un refresh token revocado (rotación
   concurrente: otra pestaña, un reintento o un remontaje de React), la API
   respondía 401 **y además enviaba `delete_cookie`**. Si la cookie del navegador
   ya era la nueva de una rotación reciente, esa cabecera la destruía: la sesión
   quedaba muerta y cualquier recarga volvía al login. Ahora un refresco
   rechazado no toca la cookie (el logout sigue limpiándola).
2. **Dos caminos de refresco sin candado común.** `restoreSession()` llamaba
   `/v1/auth/refresh` directamente mientras `apiFetch` usaba `refreshAccessToken()`
   con su propio candado; ambos podían salir a la vez y provocar el punto 1.
   Ahora `restoreSession()` usa ese mismo candado: como mucho hay una rotación
   en vuelo.
3. **El reintento con el token de la pestaña se cortaba.** `restoreSession()` solo
   probaba el token guardado (`sessionStorage`) si la cookie faltaba; si la
   cookie existía pero era inválida (`invalid_refresh_token`) volvía al login sin
   intentar nada más. Ahora prueba, en orden, el refresco con la cookie y el
   token guardado, y solo vuelve al login cuando ambos fallan con 401.
4. **Las descargas no refrescaban el token.** `apiDownload()` (PDF de documentos
   y respaldo) no renovaba el access token vencido y fallaba con 401; ahora
   reintenta con el mismo refresco que el resto de llamadas.

### Verificación

Prueba nueva `test_refresh_invalido_no_borra_la_cookie` (`tests/test_auth.py`):
un refresco rechazado no emite `Set-Cookie` y la cookie vigente de la rotación
sigue funcionando. `python -m compileall` correcto; la suite completa queda
pendiente de ejecutarse en el entorno con Docker (`docs/08` §10).

### Causa de entorno que puede quedar (por confirmar)

La cookie solo viaja si el panel y la API comparten «sitio» para el navegador.
Con `SameSite=lax` y la configuración local (`PUBLIC_API_URL=http://localhost:8000`)
funciona al abrir el panel en `http://localhost:4321`; si se abre por
`127.0.0.1`, una IP de red o un dominio de túnel, el navegador considera otro
sitio y **no guarda la cookie** (entonces sobrevive 15 minutos por el token de
la pestaña y después vuelve al login). Opciones: abrir siempre por `localhost`,
usar el proxy de mismo origen de `docs/08` §6, o en HTTPS poner
`REFRESH_COOKIE_SAMESITE=none` con `REFRESH_COOKIE_SECURE=true`.

## 19. Organización del repositorio (9 de diciembre de 2026)

A petición del dueño se revisó la estructura de la raíz y la configuración por
entorno.

**Plantillas de variables de entorno: de 3 a 2.** Cada archivo tiene un dueño y
un ciclo de vida distinto: el `.env.example` de la raíz lo lee Docker Compose (y
sirve de referencia para correr la API sin Docker, `11` §4) y
`frontend/.env.example` contiene solo las variables `PUBLIC_*` que Astro incrusta
en el build. `backend/.env.example` se **eliminó**: duplicaba ~30 claves del
archivo de la raíz, ya se había desincronizado (faltaban las variables de
semilla) y nada lo cargaba automáticamente (sin `python-dotenv` ni `--env-file`).
La referencia completa de variables del backend es ahora el `.env.example` de la
raíz (`docs/08` §5 y `docs/11` §2–3 actualizados).

**Informes fuera de la raíz.** `INFORME-AUDITORIA-EMC-2026-12-08.md`,
`INFORME-TESTS-Y-LIMPIEZA-2026-12-08.md` y `reporte-validacion-flujos.md` se
movieron a `docs/informes/` (sin referencias que actualizar). `GUIA-PRUEBAS-REALES.md`
permanece en la raíz porque README la enlaza como guía de arranque. La estructura
de `docs/11` §2 y el índice de README se actualizaron (incluye `tools/`, que
faltaba en el diagrama).

## 20. Endurecimiento: lista de seguridad (9 de diciembre de 2026)

Verificación ítem por ítem de `docs/04` §8 contra el código, con los huecos
cerrados en esta entrega.

| Ítem (`docs/04` §8) | Estado |
|---|---|
| Acceso 15 min, refresh rotativo en cookie httpOnly, Argon2id, bloqueo tras 5 intentos (15 min) | ✅ Verificado (`auth/service.py`: `MAX_FAILED_LOGINS`, `LOCK_MINUTES`) |
| Rol por ruta, filtro por propietario (`core/scope.py`) y pruebas negativas | ✅ Verificado |
| Público: Turnstile, honeypot, límite de tasa, tamaño máximo de carga | ✅ Verificado (`core/public_guard.py`, `leads/router.py`) |
| Chat: sin herramientas de escritura, salida filtrada, defensa ante inyección | ✅ Fase 4 (`chat/guard.py`) |
| Interna: `X-Internal-Key` en tiempo constante, `X-Webhook-Secret`, n8n sin acceso a la base, la API nunca abre SMTP | ✅ Verificado |
| Archivos: URL firmada con vencimiento y validación de tipo/tamaño | ✅ Verificado (`files/service.py`) |
| Plantillas: Jinja2 en sandbox, WeasyPrint sin red | ✅ Verificado (`documents/pdf.py`: `SandboxedEnvironment`, `SafeFetcher`) |
| Auditoría de estados, reasignaciones, publicación, descuentos y exportaciones | ✅ Verificado; en esta entrega se añadió la auditoría de la **descarga del respaldo** (`respaldo_descargado`). El CSV de reportes se arma en el navegador con datos ya autorizados |
| CI con `pip-audit` y `npm audit` | ✅ Nuevo `.github/workflows/quality.yml`: Ruff, compilación, `pip-audit`, `npm audit`, suite PostgreSQL 16 y build de Astro (WeasyPrint con sus librerías de sistema) |
| HTTPS, cabeceras de seguridad y CORS estricto | ✅ CORS ya era estricto (orígenes explícitos + credenciales); **cabeceras nuevas** en `main.py`: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` y HSTS cuando la petición llega por HTTPS |
| Respaldos | ⛔ Omitidos por decisión del dueño (`§17`) |

**Defecto corregido** (del reporte de validación): el correo de restablecimiento
podía llevar un **enlace relativo** si `panel_url` no estaba configurado. Ahora
la base es `panel_url` y, en su defecto, `public_site_url` + `/panel`; solo como
último recurso queda el enlace relativo (`auth/service.py`).

**Pruebas:** `test_fase5_respaldo.py` comprueba además las cabeceras de
seguridad y que la descarga del respaldo escribe el registro de auditoría.
`compileall` correcto; YAML del workflow validado. La suite completa y el build
de Astro quedan pendientes de ejecutarse en el entorno del dueño o en CI.

**Pendiente de la fase:** prueba de carga (k6 o Locust, `docs/08` §8) y paso a
LLM de pago (proveedor y presupuesto por decidir con el dueño).

## 21. Corrección de visualización en los paneles (9 de diciembre de 2026)

El dueño reportó que las tablas mostraban códigos y números en lugar de nombres
y que los botones no aparecían. Revisión de `PanelApp.tsx`, `panel.css` y los
demás paneles contra `docs/03`:

**IDs crudos en lugar de nombres (corregidos)**

1. Ventana de la oportunidad: «Empresa» mostraba `company_id` (número) y no
   había fila de ejecutivo. Ahora muestra nombre de empresa, ejecutivo y etapa
   con su etiqueta.
2. Ventana de la empresa: «Ejecutivo» mostraba `owner_executive_id` (número).
   Ahora el nombre visible del ejecutivo.
3. Ventana de la reserva: sin empresa ni ejecutivo y estado en crudo; ahora
   empresa, ejecutivo y estado con etiqueta.
4. Lista de Oportunidades: solo el código `EMC-xxxxx`; ahora empresa y ejecutivo.
5. Lista de Reservas y ventas: solo códigos de stand y oportunidad; ahora empresa
   y ejecutivo. El «Exportar CSV» de esta lista exportaba `lead_id` bajo el
   encabezado `empresa_id`; ahora exporta nombres (stand, oportunidad, empresa,
   paquete, ejecutivo) por la vía única `toCsv`/`downloadBlob` (recomendación del
   informe de limpieza).

Se centralizaron las traducciones en los helpers `companyNameOf()` y
`executiveLabel()` (el ejecutivo se resuelve por la lista de ejecutivos, el
perfil propio o el nombre del usuario en sesión; nunca el número).

**Botones que no aparecían (corregidos)**

6. La fila de Empresas no usaba la estructura del panel (`panel-list-row-main` +
   `panel-row-actions`) y su botón quedaba sin estilo; ahora la fila usa la
   estructura canónica y lleva las acciones «Ver detalle» e «Invitar».
7. Con el reset de Tailwind cualquier botón sin clase quedaba **transparente**
   (fondo sin borde): se añadió en `panel.css` una regla de seguridad que da
   estilo a todo botón sin clase dentro del panel. No puede volver a haber
   botones invisibles.

**Otras mejoras de la revisión:** el formulario «Reservar stand» de la ventana de
la empresa estaba limitado al ejecutivo y el administrador no podía usarlo; ya
está disponible para ambos roles (la API lo permite, `docs/04` §6.4).

**Verificación:** auditorías estáticas web sin hallazgos (`audit_web.py imports`);
el build de Astro y la revisión visual quedan pendientes de ejecutarse en el
entorno del dueño.
