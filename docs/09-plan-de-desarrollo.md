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
| 2. Sitio y panel del ejecutivo | Sitio conectado a la API (plano de 3 estados, paquetes, formulario flotante corto), constancia PDF, WhatsApp; panel del ejecutivo y del administrador con plano interactivo y ventanas flotantes; workflows `dispatch_outbound`, `tick`, `error_notify` | **Salida a producción**; un cliente de prueba completa el flujo y recibe el correo enviado por n8n; bloqueo liberado sin n8n |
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
| 0. Fundamentos | ✅ Terminada | `tests/test_auth.py`, `tests/test_health.py`, `tests/test_internal.py` |
| 1. Núcleo comercial | ✅ Terminada | `tests/test_fase1_*.py` (5 archivos) |
| 2. Sitio y panel del ejecutivo | ⏳ Pendiente | — |

**Verificación del 5 de diciembre de 2026:** suite completa en verde sobre
PostgreSQL 16 (70 pruebas, migraciones de Alembic aplicadas al arrancar).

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
