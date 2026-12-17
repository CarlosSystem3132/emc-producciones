# Arquitectura

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Datos y API: `04`. Flujos: `06`. Entornos: `08`.

---

## 1. Componentes

```
[Sitio Astro público]──┐
 Hostinger (estático)  │
[Paneles Astro]        │  HTTPS + JWT  [API FastAPI]─┬──► PostgreSQL (Neon)  ← fuente de verdad
 panel.dominio         ├────────────► Render (Docker)└──► Cloudflare R2 (archivos)
                       │                   ▲  │
                       │  /v1/internal/*   │  │ webhook outbound-ready
                       │  X-Internal-Key   │  ▼
                       │              [n8n Community]──► SMTP Hostinger (correo de EMC)
                       │              Northflank Sandbox
                       │
                       │  [Scheduler externo Northflank]── tick cada 1 min · daily 08:00
[cron-job.org] ── vigilancia independiente de salud
```

| Componente | Responsabilidad |
|---|---|
| Sitio público | Plano, paquetes, formulario corto, chat, WhatsApp. Lee de `/v1/public`; **la página existente no se reconstruye** |
| Paneles | App Astro con islas interactivas en `panel.dominio`, responsive |
| API FastAPI (Render) | **Toda la lógica de negocio**; única que escribe en la base de la aplicación. Expone endpoints internos idempotentes para tareas programadas; no aloja un scheduler crítico dentro del proceso web |
| n8n (Northflank) | Transporte de correo: envía por SMTP y recoge respuestas por IMAP. No contiene reglas de negocio ni accede directamente a la base de la aplicación |
| PostgreSQL (Neon) | Fuente de verdad y auditoría |
| Cloudflare R2 | Comprobantes y contratos subidos |
| Hostinger | Dominio, sitio y paneles estáticos, buzón SMTP de EMC |

**Por qué Northflank:** Render Free bloquea SMTP saliente (465/587) y duerme la API tras 15 minutos. Northflank Sandbox aloja n8n y dos cron jobs externos. Estos cron jobs despiertan la API y disparan `tick`/`daily`; por ello, los vencimientos no dependen de un proceso web siempre activo. n8n transporta correo saliente SMTP y entrante IMAP; la API conserva toda la lógica comercial.

### 1.1 Reparto API / n8n

| Tema | API | n8n |
|---|---|---|
| Estados, precios, permisos, exclusión, topes | Decide | Nunca |
| Qué enviar y a quién | Arma el mensaje y lo deja `en_cola` en `outbound_messages` | — |
| Enviar el correo | No abre SMTP | Envía con la credencial SMTP |
| Resultado del envío | Registra estado, reintentos y efectos | Lo informa |
| Cuándo ejecutar tareas | Northflank Cron invoca `/v1/internal/automation/tick` cada minuto y `/daily` a las 08:00; la API ejecuta lógica transaccional idempotente | No decide ni programa reglas de negocio |
| Credenciales SMTP/IMAP | No las guarda | Las guarda cifradas |

### 1.2 Automatización externa y transporte de correo

n8n transporta correo saliente y entrante mediante `dispatch_outbound` e `ingest_inbound`; `error_notify` es auxiliar. Las tareas críticas `tick` y `daily` las dispara Northflank Cron, en procesos programados independientes del contenedor web de Render. `tick` se ejecuta cada minuto para cumplir los vencimientos y avisos de negociación; `daily` se ejecuta a las 08:00, hora de La Paz. Ambos llaman endpoints internos autenticados. La API realiza transacciones, deduplicación y auditoría. Los disparos repetidos son seguros. No se depende de un bucle `asyncio` residente en Render Free.

| Workflow / tarea | Disparador | Llamada |
|---|---|---|
| `dispatch_outbound` (n8n) | Cada minuto en ventana operativa y webhook `outbound-ready` | `outbound/claim` → SMTP → `outbound/{id}/result` |
| `ingest_inbound` (n8n) | IMAP Trigger/polling de buzón EMC | Obtiene correo entrante → `POST /v1/internal/inbound/ingest`; API correlaciona y deriva |
| `error_notify` (n8n, auxiliar) | Error Trigger | `POST /v1/internal/alerts/system` |
| `tick` (Northflank Cron) | Cada minuto | `POST /v1/internal/automation/tick` |
| `daily` (Northflank Cron) | Diario 08:00, La Paz | `POST /v1/internal/automation/daily` |

Contrato completo en `04` §6.6 y reglas en `06` §3. Autenticación: `X-Internal-Key` para llamadas a la API y `X-Webhook-Secret` para webhooks de activación. Northflank Cron reintenta las llamadas fallidas; `tick` y `daily` son idempotentes y recuperan vencimientos atrasados. Si un webhook de correo se pierde, el siguiente ciclo de `dispatch_outbound` reclama la cola desde la base. n8n no escribe directamente en PostgreSQL.

### 1.3 Dominios y disponibilidad

- `dominio`, `panel.dominio` y `api.dominio` comparten dominio raíz (cookie httpOnly del refresh token). CORS estricto.
- El plano consulta cada 10–15 s con ETag; `GET /v1/public/stands` se cachea 5 s en memoria.
- `/health` no toca la base; `/ready` sí.

### 1.4 Estructura del repositorio

```
emc-producciones/
├── render.yaml
├── AGENTS.md
├── docs/
├── backend/
│   ├── Dockerfile · requirements.txt · alembic.ini
│   ├── alembic/            env.py · versions/
│   ├── app/
│   │   ├── main.py         monta los routers con el prefijo de rol
│   │   ├── core/           config · db · errors · pagination · security · deps · scope · health
│   │   │                   business_hours · clock · public_guard
│   │   └── modules/        corte vertical por dominio
│   │       └── <dominio>/  models.py · schemas.py · repository.py · service.py · router.py
│   └── tests/
├── n8n/  (workflows/ · README.md)
├── templates/
├── design/
└── frontend/  (Astro: sitio y paneles)
```

El inventario real de módulos, archivos y desviaciones frente a este documento está
en `docs/14` §2 y §3.

**`core/`** es infraestructura transversal, sin dominio. Incluye `scope.py`, que
define el filtro de propietario de **una sola vez** (`docs/04` §5) y que todos los
módulos usan; `health.py`, con `/health` (sin base) y `/ready` (con base)
(`docs/02` §1.3); y `deps.py`, con las dependencias de FastAPI.

**`modules/<dominio>/`** reúne lo que pertenece a un dominio:

| Archivo | Contenido |
|---|---|
| `models.py` | Modelo ORM del dominio |
| `schemas.py` | Esquemas Pydantic de entrada y los `*_out` de respuesta |
| `repository.py` | Acceso a datos propio del dominio |
| `service.py` | Reglas de negocio y casos de uso |
| `router.py` | Rutas HTTP: `admin_router` (`/v1/admin`) y/o `exec_router` (`/v1/exec`) |

La cadena de llamada es `router → service → repository`. El filtro de propietario
no se reimplementa por módulo: sale de `core/scope.py`, que es **la única capa de
repositorio** del filtro (`docs/04` §5). Un módulo lleva `repository.py` cuando
tiene acceso a datos propio además de ese filtro.

**`main.py`** monta cada `admin_router` y `exec_router` con su prefijo, de modo
que la superficie de `docs/04` §6.3 y §6.4 no depende de la distribución interna.

#### Módulos

La tabla lista los archivos de cada módulo y la fase en la que nace (`docs/09`).
El estado de implementación y las desviaciones se llevan en `docs/14` §3 y §5.

| Módulo | Contenido | Fase |
|---|---|---|
| `auth` | models · schemas · service · router | 0 |
| `internal` | models · router · service · tasks | 0 |
| `users` | models · schemas · service · router | 1 |
| `settings` | models · schemas · service · router | 1 |
| `audit` | models · schemas · service · router | 1 |
| `stands` | models · schemas · service · router | 1 |
| `packages` | models · schemas · router | 1 |
| `companies` | models · schemas · repository · service · router | 1 |
| `leads` | models · schemas · service · router | 1 |
| `reservations` | models · schemas · service · router | 1 |
| `assignment` | models · schemas · service · router | 1 |
| `duplicates` | models · schemas · service · router | 1 |
| `imports` | models · schemas · service · router | 1 |
| `pricing` | service | 1 |
| `notifications` | models · service · router | 2 |
| `dashboard` | service · router | 2 |
| `outbound` | models · schemas · service · router · invitations · suppression | 2–3 |
| `templates` | models · schemas · service · router | 3 |
| `documents` | models · schemas · service · router · context · templating · pdf | 3 |
| `chat` | models · schemas · service · router (solo FAQ) | 4 |
| `faq` | models · schemas · service · router | 4 |
| `reports` | service · router | 5 |
| `files` | service · router | — |
| `backup` | service · router | — |

Un módulo nace cuando su fase lo necesita. `files` y `backup` responden a
`docs/04` §8 (archivos y respaldos manuales) y no pertenecen a una fase propia.

`internal/` conserva routers delgados: las rutas delegan en `tasks.py` (rutinas de
`tick` y `daily`) y en `service.py` (`automation_runs` y salud de automatización).
Las tareas programadas **no** se ejecutan dentro del proceso web: las dispara
Northflank Cron sobre `/v1/internal/automation/tick` y `/daily` (`docs/12` DEC-12,
`docs/08` §11.1).

---

## 2. Secuencia crítica: solicitud web

```
Cliente → Sitio: elige stand(s) y opción de compra → «Continuar solicitud» → formulario flotante (5 campos) → Turnstile
Sitio → API: POST /v1/public/requests (Idempotency-Key)
API: transacción única
     1) busca o crea empresa (duplicados sin fusionar)
     2) crea contacto y lead (origen web)
     3) conserva el ejecutivo propietario de la empresa o asigna uno por equidad (con candado)
     4) bloquea TODOS los stands en orden ascendente de id; si alguno falla → rollback → 409
     5) registra stand_events, activities, notifications
     6) crea la constancia y deja en outbound_messages el correo al cliente y el aviso al ejecutivo
API → Cliente: 201 {codigo, expira_en, ejecutivo, enlace_constancia, enlace_whatsapp}
API → n8n: webhook outbound-ready (sin esperar respuesta)
n8n: reclama los mensajes, envía y reporta
```

Sin stands seleccionados (botón de WhatsApp o chat), los pasos 4 y 5 de stands se omiten y se devuelve solo el enlace `wa.me`. Si n8n no está disponible, los mensajes quedan `en_cola` y salen en la siguiente ejecución.

---

## 3. Bloqueo atómico y expiración

```sql
UPDATE stands
   SET status = 'bloqueado_temporal',
       hold_expires_at = now() + make_interval(mins => :hold_minutes),
       held_by_lead_id = :lead_id, updated_at = now()
 WHERE id = :stand_id AND enabled = true
   AND (status = 'disponible'
        OR (status = 'bloqueado_temporal' AND hold_expires_at <= now()))
RETURNING id;
```

- Cero filas → conflicto (409).
- **Lectura:** un bloqueo vencido se expone como `disponible`; la lectura no sustituye la transición persistida. Northflank Cron dispara el procesamiento de expiraciones cada minuto.
- **Liberación persistida:** `tick` (Northflank Cron → endpoint interno FastAPI) llama al servicio de liberación, escribe `stand_events` y `audit_log`, actualiza la reserva y notifica. El correo N1 solo se encola si existe plantilla y destinatario elegible.
- Al pasar a `reservado`, `hold_expires_at = NULL`.
- **Toma de un bloqueo vencido:** antes del `UPDATE` se lee la fila con `SELECT ... FOR UPDATE`; si estaba vencida, se escribe el evento de expiración y se encola N1 para el titular anterior con clave `N1:{lead}:{stand}`.
- Varios stands: siempre en orden ascendente de `id` (evita interbloqueos).

**Estado público:** el sitio muestra 3 estados. `bloqueado_temporal` y `reservado` se publican como **Reservado**; el plano público nunca expone temporizadores ni datos de clientes.


## 4. Scheduler fiable y expiraciones

Render Free puede suspender el contenedor web. Por ello, **ninguna expiración comercial depende de un bucle residente dentro de FastAPI**. Northflank Cron ejecuta dos tareas independientes: `tick` cada minuto y `daily` a las 08:00 (`America/La_Paz`). El primer endpoint procesa bloqueos iniciales y negociaciones vencidas, avisos a 10 minutos y recuperación de tareas atrasadas. El segundo procesa alertas de inactividad y mantenimiento.

Los cron jobs llaman a la API con `X-Internal-Key`, timeout de hasta 90 segundos y reintentos. La API aplica `FOR UPDATE SKIP LOCKED`, transacciones y claves de deduplicación. Si Render está dormido, la llamada lo despierta; si el primer intento no alcanza a completar el arranque, el cron reintenta. Se supervisa el último `automation_run` y se genera alerta crítica cuando el latido supera el umbral configurado. n8n detenido no impide liberar stands.

## 5. Correo centralizado: entrada y salida

El remitente y `Reply-To` de todos los mensajes son `ventas@expoinmobiliariayconstruccion.com`. `dispatch_outbound` envía por SMTP Hostinger. `ingest_inbound` lee el mismo buzón por IMAP y entrega el mensaje a `/v1/internal/inbound/ingest`. La API correlaciona `In-Reply-To`, `References`, destinatario y metadatos propios para identificar empresa, conversación y ejecutivo. Si no existe correlación inequívoca, crea un caso pendiente de revisión del administrador. El ejecutivo recibe una notificación del panel; la respuesta no se reenvía a una dirección personal como mecanismo de asignación.

La credencial SMTP e IMAP se guarda únicamente en n8n. El contenido entrante se trata como dato no confiable; nunca como instrucciones para agentes o herramientas.
