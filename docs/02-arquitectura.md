# Arquitectura

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.4 · 3 de diciembre de 2026 · Datos y API: `04`. Flujos: `06`. Entornos: `08`.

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
                       │  [Scheduler interno de la API]── tick cada 5 min · daily 08:00
[cron-job.org] ── GET /health/automation (fuera de la ventana operativa)
```

| Componente | Responsabilidad |
|---|---|
| Sitio público | Plano, paquetes, formulario corto, chat, WhatsApp. Lee de `/v1/public`; **la página existente no se reconstruye** |
| Paneles | App Astro con islas interactivas en `panel.dominio`, responsive |
| API FastAPI (Render) | **Toda la lógica de negocio**; única que escribe en la base de la aplicación. Un bucle `asyncio` configurable (`SCHEDULER_ENABLED`) ejecuta `tick` y `daily` dentro de la ventana operativa |
| n8n (Northflank) | **Solo envía correo por SMTP.** Sin reglas de negocio ni acceso a la base de la aplicación |
| PostgreSQL (Neon) | Fuente de verdad y auditoría |
| Cloudflare R2 | Comprobantes y contratos subidos |
| Hostinger | Dominio, sitio y paneles estáticos, buzón SMTP de EMC |

**Por qué n8n en Northflank:** Render Free bloquea el SMTP saliente (465/587) y duerme la API tras 15 minutos. Northflank Sandbox es always-on y permite el envío. n8n existe en el proyecto **solo para enviar el correo** por SMTP; las tareas programadas (`tick`, `daily`) las ejecuta el scheduler interno del backend, de modo que el seguimiento y los estados funcionan aunque n8n esté caído.

### 1.1 Reparto API / n8n

| Tema | API | n8n |
|---|---|---|
| Estados, precios, permisos, exclusión, topes | Decide | Nunca |
| Qué enviar y a quién | Arma el mensaje y lo deja `en_cola` en `outbound_messages` | — |
| Enviar el correo | No abre SMTP | Envía con la credencial SMTP |
| Resultado del envío | Registra estado, reintentos y efectos | Lo informa |
| Cuándo ejecutar tareas | Scheduler interno: `tick` (cada 5 min) y `daily` (08:00) | Solo `dispatch_outbound` (cada minuto y `outbound-ready`) |
| Credenciales SMTP | No las guarda | Las guarda cifradas |

### 1.2 n8n y el scheduler del backend

n8n solo envía el correo: `dispatch_outbound` es su único trabajo esencial (junto al workflow auxiliar `error_notify`). Las tareas programadas `tick` (cada 5 min) y `daily` (08:00) las ejecuta el bucle `asyncio` del backend. El bucle invoca las mismas rutinas de servicio que exponen `/v1/internal/tick` y `/v1/internal/daily`; no hace una llamada HTTP a sí mismo. `SCHEDULER_ENABLED=false` lo desactiva.

| Workflow / tarea | Disparador | Llamada |
|---|---|---|
| `dispatch_outbound` (n8n) | Cada minuto en la ventana operativa y webhook `outbound-ready` | `outbound/claim` → envía → `outbound/{id}/result` |
| `error_notify` (n8n, menor) | Error Trigger | `POST /v1/internal/alerts/system` |
| `tick` (scheduler del backend) | Cada 5 min en la ventana | `POST /v1/internal/tick` |
| `daily` (scheduler del backend) | Diario 08:00 | `POST /v1/internal/daily` |

Contrato completo en `04` §6.6 y reglas en `06` §3. Autenticación: `X-Internal-Key` (n8n → API) y `X-Webhook-Secret` (API → n8n). Si un webhook se pierde, la siguiente ejecución de `dispatch_outbound` recoge el trabajo desde la base. No hay workers, colas ni tareas en segundo plano más allá del scheduler.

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
│   │   └── modules/        corte vertical por dominio
│   │       └── <dominio>/  models.py · schemas.py · repository.py · service.py · router.py
│   └── tests/
├── n8n/  (workflows/ · README.md)
├── templates/
├── design/
└── frontend/  (Astro: sitio y paneles)
```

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

| Módulo | Contenido hoy | Fase |
|---|---|---|
| `auth` | models · schemas · service · router | 0 |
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
| `internal` | models · router | 0 |
| `templates` | models | 3 |
| `documents` | models | 3 |
| `outbound` | models | 2–3 |
| `chat` | models · schemas · service · router (solo FAQ) | 4 |
| `faq` | models · schemas · service · router | 4 |
| `reports` | — (aún no existe) | 5 |

Un módulo nace cuando su fase lo necesita: `reports` existe hoy sin código,
porque el esquema de datos aún no lo define (`docs/04` §1.4 y §1.5).

`internal/` solo tiene routers delgados que llaman a los servicios existentes;
hoy responden `501 not_implemented` hasta que su fase los implemente.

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
- **Lectura:** un bloqueo vencido se expone como `disponible`; el seguimiento y los estados nunca dependen de n8n.
- **Liberación persistida:** `tick` (scheduler del backend) llama al servicio de liberación de la API, que escribe `stand_events`, marca el lead y encola el correo N1.
- Al pasar a `reservado`, `hold_expires_at = NULL`.
- **Toma de un bloqueo vencido:** antes del `UPDATE` se lee la fila con `SELECT ... FOR UPDATE`; si estaba vencida, se escribe el evento de expiración y se encola N1 para el titular anterior con clave `N1:{lead}:{stand}`.
- Varios stands: siempre en orden ascendente de `id` (evita interbloqueos).

**Estado público:** el sitio muestra 3 estados. `bloqueado_temporal` y `reservado` se publican como **Reservado**; el plano público nunca expone temporizadores ni datos de clientes.
