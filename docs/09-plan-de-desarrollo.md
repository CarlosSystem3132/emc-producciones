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
| 2. Sitio y panel del ejecutivo | Sitio y paneles conectados a la API; empresas, oportunidades, actividades, inventario, paquetes, ejecutivos y reservas; tres workflows activos | 🟡 Implementación local ejecutable; correo probado en Mailpit. Falta probar con stand y ejecutivo asignado; falta SMTP real y despliegue |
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
| 2. Sitio y panel del ejecutivo | 🟡 Implementación local; aceptación pendiente | Sitio conectado (stands, paquetes, rubros y solicitud), constancia PDF firmada, `/panel/` con login por rol mediante correo y contraseña, sin cambio obligatorio al primer ingreso; paneles y tres workflows locales. |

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
cambios existentes; las cuentas locales requieren cambiar su contraseña al
primer acceso. El catálogo se puede editar desde el panel: stands (incluida su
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
