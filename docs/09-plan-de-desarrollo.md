# Plan de desarrollo e implementación

## Plataforma Comercial EMC Expo El Alto 2027

## Objetivo

Vender los **52 stands** de la Expo Inmobiliaria y Construcción EMC El Alto 2027
(21, 22 y 23 de abril de 2027) y dar al administrador y a los ejecutivos **control
y seguimiento automatizado** de sus ventas: inventario en tiempo real, CRM,
reservas, documentos, envíos de correo y reportes.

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
| Tareas programadas | Dos Cron Jobs de Northflank: `tick` cada minuto y `daily` a las 08:00 | Invocan endpoints internos autenticados; la API aplica transacciones. No depende de un scheduler residente en Render Free |
| Automatización | n8n Community: SMTP saliente (`dispatch_outbound`) e IMAP entrante (`ingest_inbound`); la API decide y correlaciona | Northflank Sandbox (always-on, base propia) |
| Chat | Solo preguntas frecuentes (FAQ); sin IA ni proveedores externos | Dentro de FastAPI |
| Agentes IA (paneles) | Prototipo visual de frontend; ejemplos estáticos, sin llamadas, guardado de prompts ni backend | Panel de administrador y ejecutivo |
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
| 1. Núcleo comercial | Migración de ajuste (`04`); usuarios y ejecutivos, ajustes, zonas, **administración de stands y paquetes**, regla de precio, máquina de estados con bloqueo atómico y servicio de liberación, venta directa, empresas y contactos, seguimiento por etapas, importación CSV con duplicados, aprobación de importaciones de ejecutivos y asignación por menor cartera activa, auditoría | 10 intentos simultáneos sobre un stand dan 1 éxito; permisos entre ejecutivos; 5 empresas importadas |
| 2. Sitio y panel del ejecutivo | Sitio conectado a la API (plano de 3 estados, paquetes, formulario flotante corto), constancia PDF, WhatsApp; panel del ejecutivo y del administrador con plano interactivo y ventanas flotantes; workflow `dispatch_outbound` y `error_notify`; Northflank Cron (`tick` cada minuto) | Sitio y paneles operativos; correo probado en Mailpit; solicitud con stand y ejecutivo asignado |
| 3. Documentos e invitaciones | Plantillas EXPOINCO (publicar = aprobar), asistente «Nuevo documento» (precio, descuento, PDF, envío automático por correo), invitación inicial tras importación confirmada/aprobada y reenvío explícito, lista de exclusión, N1, panel Envíos | Invitación a las 5 empresas sin incidentes; un ejecutivo envía un documento de una plantilla publicada |
| 4. Chat | Preguntas frecuentes (chat solo FAQ, con «Déjanos tus datos» y WhatsApp), panel Chat y FAQ | Conversaciones revisadas por el administrador; respuestas solo desde FAQ verificadas |
| 5. Reportes y endurecimiento | Dashboards, reportes CSV, tarea `daily` de Northflank Cron, seguridad, prueba de carga, restauración del respaldo manual | Lista de seguridad cerrada; carga objetivo sostenida |
| 6. Aceptación | Pruebas con el administrador y los 4 ejecutivos, capacitación, congelamiento | Aceptación firmada |

## 2. Criterios de aceptación (toda tarea)

- Estructura organizada y modular; código limpio, tipado y documentado.
- Sin código duplicado ni redundante.
- Pruebas funcionales de la tarea en verde.
- Documento afectado actualizado en la misma entrega.


## 3. Hitos obligatorios añadidos en v1.5

1. **Cartera:** probar reparto por cantidad de empresas activas, con exclusión de `descartada`, desempate rotativo y concurrencia.
2. **Importaciones:** probar importación administrativa con tres modos (equitativo, ejecutivo específico, sin asignar); importación ejecutiva pendiente sin creación/envío; aprobación/rechazo individual y masiva; duplicados sin invitación.
3. **Reservas:** probar bloqueo inicial, aviso al minuto 20, inicio de negociación, aviso 10 minutos antes, expiración automática y extensión solo administrativa con motivo.
4. **Scheduler:** detener n8n y comprobar que los stands se liberan; simular Render dormido y comprobar que Cron despierta la API y reintenta.
5. **Correo:** probar `From` y `Reply-To` centralizados, IMAP entrante, correlación con lead y ejecutivo, y bandeja de revisión de correos ambiguos.
6. **Constancia:** verificar que incluye empresa, stand, paquete, precio snapshot, moneda, ejecutivo y fecha límite; el correo de confirmación contiene enlace temporal sin adjunto.

## 4. Parámetros que deben quedar definidos antes de producción

- `negotiation.minutes`: duración comercial de negociación, definida por el administrador. No existe un valor predeterminado productivo; bloquear inicio de negociación si falta.
- `negotiation.warning_minutes`: 10 minutos por defecto, modificable por administrador.
- Buzón central y credenciales SMTP/IMAP: `ventas@expoinmobiliariayconstruccion.com`, verificadas en Hostinger.
- SPF, DKIM, DMARC, límites de envío y ventana operativa.
