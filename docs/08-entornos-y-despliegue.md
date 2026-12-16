# Entornos y despliegue

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Stack: `09`. Arquitectura: `02`. Workflows: `06` §3.

---

## 1. Entornos

| Entorno | Servicios | Notas |
|---|---|---|
| Local | Docker Compose: `api`, `n8n`, `db`, `mailpit` (+ `minio` opcional) | Datos ficticios; `.env` fuera de Git; n8n envía a Mailpit |
| Producción | API en Render, base en Neon, n8n en Northflank, archivos en R2, sitio y paneles en Hostinger | Mismo despliegue desde la Fase 2; hasta la aceptación (Fase 6) solo datos ficticios |

Migraciones Alembic antes de levantar la API; compatibles hacia atrás.

## 2. Servicios y límites que condicionan el diseño

| Servicio | Plan | Límite relevante | Consecuencia |
|---|---|---|---|
| Render | Free, Docker, 512 MB, 0,1 CPU | Se duerme tras 15 min sin tráfico (~1 min en despertar); **bloquea el SMTP saliente (465 y 587)**; disco efímero | La API no envía correo; n8n transporta SMTP/IMAP; Northflank Cron ejecuta `tick` cada minuto y `daily` a las 08:00; un PDF a la vez |
| Neon | Free, 1 GB | 100 h de cómputo al mes; suspende la base tras 5 min de inactividad | Ventana operativa lunes–sábado 08:00–20:00; `/health` no toca la base |
| Northflank | Sandbox | Always-on; 2 servicios, 1 base de datos y 2 cron jobs | n8n corre con base propia para SMTP/IMAP; los 2 cron jobs ejecutan `tick` cada minuto y `daily` a las 08:00 llamando a la API |
| Cloudflare R2 | Free, 10 GB | — | Comprobantes y contratos subidos |
| Hostinger | Premium | Buzón SMTP del dominio, 200 correos/hora | Tope diario y lotes por debajo de ese límite |
| GitHub Actions | Free, 2.000 min/mes | — | CI |
| cron-job.org / UptimeRobot | Free | — | Vigilancia externa redundante de `/health/automation` y último latido de Cron |
| Sentry | Free, 5.000 errores/mes | — | Errores de API y frontend |

## 3. Render (API)

- `render.yaml` en la raíz del repositorio; runtime Docker con contexto en la raíz y `backend/Dockerfile` (Python 3.12, Pango/Cairo para WeasyPrint, usuario sin privilegios). El contexto raíz es necesario para copiar `templates/layouts/expoinco/` a la imagen de la API.
- Dominio personalizado `api.dominio` (comparte dominio raíz con `panel.dominio` para la cookie del refresh token).
- Comando de arranque: migraciones Alembic y luego Uvicorn.
- Salud: `GET /health` (sin base) y `GET /ready` (con base).
- Variables de entorno en el panel de Render (§5); nunca en el repositorio.

## 4. n8n (Northflank)

- Servicio con la imagen oficial `n8nio/n8n` (versión fija, Community Edition) y su base PostgreSQL del plan Sandbox.
- URL pública HTTPS para los webhooks (`WEBHOOK_URL`); la API los llama con `X-Webhook-Secret`.
- **Credenciales:** una credencial SMTP por cuenta de envío (Hostinger: `smtp.hostinger.com`, puerto 465, buzón del dominio), creada en n8n con el mismo nombre que `sender_accounts.n8n_credential`. Las contraseñas SMTP no existen en la API.
- **Workflows:** n8n ejecuta `dispatch_outbound` (SMTP saliente), `ingest_inbound` (IMAP entrante) y `error_notify` (auxiliar). Los dos cron jobs de Northflank llaman los endpoints de `tick` y `daily`; no hay scheduler crítico en Render. JSON sin secretos; credenciales y activación: `n8n/README.md`.
- **Zona horaria:** `America/La_Paz`. **Purga:** ejecuciones a los 7 días.
- Verificación de salida a producción: un correo de prueba enviado por n8n con la credencial SMTP de Hostinger debe llegar (confirma que Northflank permite el puerto 465).

## 5. Variables de entorno

**API (Render)**

```
DATABASE_URL, JWT_SECRET, JWT_ACCESS_MINUTES=15, REFRESH_DAYS=14
ALLOWED_ORIGINS, PUBLIC_SITE_URL, PANEL_URL, API_URL
TURNSTILE_SECRET, SIGNING_SECRET
INTERNAL_API_KEY, N8N_WEBHOOK_BASE_URL, N8N_WEBHOOK_SECRET
S3_ENDPOINT, S3_BUCKET, S3_KEY, S3_SECRET
SENTRY_DSN, TZ=America/La_Paz
```

**n8n (Northflank)**

```
N8N_ENCRYPTION_KEY
DB_TYPE=postgresdb, DB_POSTGRESDB_HOST, DB_POSTGRESDB_PORT, DB_POSTGRESDB_DATABASE,
DB_POSTGRESDB_USER, DB_POSTGRESDB_PASSWORD
N8N_HOST, N8N_PROTOCOL=https, WEBHOOK_URL
GENERIC_TIMEZONE=America/La_Paz, TZ=America/La_Paz
EXECUTIONS_DATA_PRUNE=true, EXECUTIONS_DATA_MAX_AGE=168
API_BASE_URL, INTERNAL_API_KEY, N8N_WEBHOOK_SECRET
N8N_BLOCK_ENV_ACCESS_IN_NODE=false (solo con acceso restringido a editores confiables)
```

**Local:** copiar `.env.example` de la raíz a `.env`; Compose lee ese archivo. Para
correr la API fuera de Compose no hay un `.env` aparte: ver `11` §4 (variables
mínimas por `export`); el `.env.example` de la raíz es la única referencia
completa de variables del backend. La
plantilla `frontend/.env.example` apunta a `http://localhost:8000` para evitar
que las pruebas locales llamen a producción. El contenedor `n8n` usa `API_BASE_URL=http://api:8000`
y `INTERNAL_API_KEY` compartida con la API. Para el correo, crear en n8n una
credencial SMTP local dirigida al host `mailpit`, puerto `1025`, sin TLS ni
autenticación. Importar los workflows y asociar esa credencial antes de activarlos.

En el entorno local, n8n tiene las
automatizaciones de envío (`dispatch_outbound` y `error_notify`) activas y las
credenciales locales ya asociadas a la API y Mailpit; `tick` y `daily` los
en producción las ejecutan los Cron Jobs de Northflank; en local se invocan manualmente. El propietario local es
`n8n@local.test`; su contraseña generada se conserva en `.local-n8n.env` (ignorado
por Git). `sender_accounts` contiene el remitente ficticio `emc@local.test` y
solo entrega correo a Mailpit; no debe reutilizarse para producción.

`docker compose down --volumes` también elimina la cuenta propietaria, los
workflows, las credenciales cifradas y la clave de cifrado guardados por n8n.
Después de un reinicio así, crea nuevamente el propietario, importa los
JSON de `n8n/workflows/` y vuelve a crear `EMC Internal API`, `EMC Webhook
Secret` y `EMC SMTP`; importar el workflow no restaura esos secretos.

**Arranque local** (requiere Docker Desktop activo):

```powershell
docker compose up -d --build db mailpit api n8n
Copy-Item frontend/.env.example frontend/.env
Set-Location frontend
npm run dev
```

Abrir el sitio en `http://localhost:4321`, el panel en
`http://localhost:4321/panel/`, Mailpit en `http://localhost:8025` y n8n en
`http://localhost:5678`. Después de que la API aplique las migraciones, sembrar
el catálogo, configuración, FAQ, plantillas y tres cuentas locales (admin y dos
ejecutivos):

```powershell
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local
```

La semilla solicita contraseñas sin mostrarlas para las cuentas locales si no se
definen sus variables. En la configuración local actual crea el administrador
`admin123@emc.com` y los ejecutivos `hebron.hernan@gmail.com` y
`Camachoarauzyemily@gmail.com`. Las cuentas pueden usar sus contraseñas desde el
primer ingreso; el panel no solicita un cambio obligatorio. La semilla registra
únicamente datos iniciales faltantes; no crea empresas ni sobrescribe cambios
del administrador. Las FAQ del chat quedan configuradas (el chat es solo FAQ,
sin IA); las plantillas quedan en borrador para revisión y publicación explícita
por el administrador. Si existe la cuenta legada `admin@local.test`, la
semilla la migra una sola vez al nuevo correo y contraseña. El catálogo parte
de las 52 posiciones de la página, $us 98/m², 9 m² por stand y los tres paquetes
oficiales. Los primeros 16 stands del plano se clasifican como exteriores y los
36 centrales como interiores. Para sembrar solo catálogo sin cuentas, agregar
`--catalog-only`.

Para ejecutar sin prompt interactivo, crear `.local-seed.env` (archivo ignorado
por Git) con `LOCAL_ADMIN_PASSWORD`, `LOCAL_EXECUTIVE_1_PASSWORD` y
`LOCAL_EXECUTIVE_2_PASSWORD`, y ejecutar:

```powershell
docker compose --env-file .local-seed.env run --rm --no-deps -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local
```

Conservar ese archivo solo mientras necesites recuperar las contraseñas iniciales;
después eliminarlo.

Los rubros locales iniciales corresponden a los tipos de expositores enumerados
en `docs/01` y a la opción «Otro». La semilla también crea, solo en local, el
remitente de prueba que conecta la cola de salida con Mailpit.

**Build Astro:** copiar `frontend/.env.example` a `frontend/.env` y configurar
`PUBLIC_API_URL`. `PUBLIC_TURNSTILE_SITE_KEY` es la clave pública de Turnstile;
`PUBLIC_PRIVACY_URL` apunta al aviso legal aprobado por EMC. Sin URL legal
configurada no se muestra un enlace inventado. Estas variables `PUBLIC_*` se
incluyen en el JavaScript entregado al navegador y nunca deben contener secretos.

## 6. Mismo origen en local

El navegador bloquea las cookies entre sitios distintos. En local, un proxy (Caddy) sirve el panel en `/` y reenvía `/api` a la API bajo el mismo host. El sitio público solo llama a `/v1/public/...` con CORS y **sin cookies**. En producción, `panel.dominio` y `api.dominio` comparten dominio raíz.

## 7. Correo

- Local: Mailpit (captura sin enviar).
- Producción: SMTP e IMAP de Hostinger desde n8n; `From` y `Reply-To` = `ventas@expoinmobiliariayconstruccion.com`. SPF, DKIM y DMARC verificados antes del primer envío; tope diario y calentamiento (`sender_accounts`). Las respuestas entrantes se correlacionan en la API y se derivan al ejecutivo propietario.

## 8. Respaldos y monitoreo

Los respaldos son **manuales desde el panel** (`03` §3.12): empresas, contactos,
oportunidades, reservas y ventas en Excel. No hay respaldos automáticos.

- Alertas al administrador (panel y correo) si la cola de envíos se atrasa, una
cuenta de envío falla o el Northflank Cron no ejecuta las tareas o el último latido está atrasado.
- Prueba de carga (k6 o Locust): 1 administrador, 4 ejecutivos y ~50 visitantes
simultáneos, con foco en el bloqueo concurrente.

## 9. Lista de verificación antes de producción

- [ ] Cookie del refresh token funciona entre `panel.dominio` y `api.dominio`.
- [ ] La API despierta y responde a n8n dentro de 90 s.
- [ ] Correo de prueba enviado por n8n con la credencial SMTP de Hostinger.
- [ ] `/v1/internal/*` responde 401 sin `X-Internal-Key`.
- [ ] Webhook perdido: el mensaje sale en la siguiente ejecución programada.
- [ ] Northflank Cron `tick` ejecuta cada minuto y persiste expiraciones aunque n8n esté detenido.
- [ ] Northflank Cron `daily` ejecuta a las 08:00 hora de La Paz.
- [ ] IMAP de Hostinger recibe respuestas y `ingest_inbound` las correlaciona; los casos no correlacionados quedan en revisión.
- [ ] `negotiation.minutes` está definido y validado antes de activar reservas en producción.
- [ ] Respaldo manual descargado desde el panel.
- [ ] Solo datos ficticios hasta la aceptación.

## 10. Suite de pruebas funcionales

La suite vive en `backend/tests/` y se ejecuta contra una **base PostgreSQL real**
(las migraciones de Alembic se aplican al arrancar, para validar también el camino
de despliegue). No usa SQLite ni dobles de base.

**Requisitos de la base de prueba**

| Requisito | Detalle |
|---|---|
| Motor | PostgreSQL 16 (línea 16; no se usan funciones de 17+) |
| Extensiones | `citext`, `pg_trgm` y `unaccent` — las migraciones las crean con `CREATE EXTENSION IF NOT EXISTS`, así que el rol de prueba necesita poder crearlas |
| Rol y base | Rol con permiso de crear extensiones y una base vacía propia de pruebas |
| Datos | Las pruebas hacen `TRUNCATE … RESTART IDENTITY CASCADE` sobre las tablas de la aplicación en cada caso: no compartir la base con datos reales |

**Configuración** (`backend/tests/conftest.py`, con valores por omisión)

| Variable | Valor por omisión | Nota |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://…@127.0.0.1:55432/emc_test` | El puerto y las credenciales se sobreescriben desde el entorno |
| `JWT_SECRET` | fijo de prueba | Solo en pruebas |
| `INTERNAL_API_KEY` | fijo de prueba | Solo en pruebas; valida `/v1/internal/*` |
| `REFRESH_COOKIE_SECURE` | `false` | El cliente de pruebas va por HTTP |
| `REFRESH_COOKIE_SAMESITE` | `lax` | Configurable (`lax`, `strict`, `none`); Render usa `none` con `Secure` para permitir refresco desde el panel web |

**Ejecución**

```bash
cd backend
python -m pytest                                     # toda la suite
python -m pytest tests/test_fase1_estados_stand.py   # un archivo
```

En el entorno Compose, iniciar la base de pruebas aislada con
`docker compose --profile testing up -d test-db` antes de ejecutar la suite.
La base de desarrollo `db` (puerto 5432) no debe usarse para pruebas: los
fixtures truncan las tablas. La base de pruebas `test-db` usa el puerto 55432.

Para ejecutar la suite desde PowerShell con esa base:

```powershell
docker compose --profile testing up -d test-db
docker compose --profile testing run --rm test-runner
```

Los casos de Argon2id se ejecutan con coste reducido (`conftest.py`) para que la
suite sea tolerable: la lógica es la misma, solo cambian los parámetros de hashing.
La suite completa de pruebas tarda alrededor de un minuto; el tiempo varía según el equipo.

La base de pruebas **no** es el contenedor `db` de Docker Compose de §1: ese es el
entorno de desarrollo con datos ficticios. Conviene una base aparte para poder
ejecutar la suite mientras el entorno local está levantado.


## 11. Scheduler externo y correo entrante — configuración de producción

### 11.1 Northflank Cron

Crear dos cron jobs dentro del proyecto Northflank Sandbox, independientes del servicio web de Render:

| Job | Frecuencia | Acción |
|---|---|---|
| `emc-automation-tick` | Cada minuto | POST `https://api.dominio/v1/internal/automation/tick` con `X-Internal-Key` |
| `emc-automation-daily` | 08:00, lunes a sábado, `America/La_Paz` | POST `https://api.dominio/v1/internal/automation/daily` con `X-Internal-Key` |

Configurar timeout de 90 s y al menos 3 intentos con pausa. El job no contiene reglas de negocio; solo dispara la API. Las ejecuciones se registran en `automation_runs`. La API debe ser idempotente. `cron-job.org`/UptimeRobot supervisa `/health/automation` y la fecha del último `tick`; no reemplaza los cron jobs.

### 11.2 IMAP de Hostinger

En n8n crear una credencial IMAP de solo lectura para el buzón central y activar `ingest_inbound`. El workflow debe conservar `Message-ID`, `In-Reply-To`, `References`, remitente, destinatario, asunto, texto y adjuntos permitidos; enviar a la API mediante `X-Internal-Key`. No guardar contraseñas en el repositorio ni en variables del frontend. La API determina la empresa y ejecutivo; los correos ambiguos quedan en revisión.

### 11.3 Condiciones de activación

Antes de producción, el administrador debe configurar `negotiation.minutes` con el plazo comercial aprobado. Si está vacío o es cero, el endpoint de inicio de negociación debe responder con error de configuración y no debe permitir iniciar una negociación. El aviso previo es 10 minutos por defecto (`negotiation.warning_minutes`).
