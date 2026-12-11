# Entornos y despliegue

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.4 · 3 de diciembre de 2026 · Stack: `09`. Arquitectura: `02`. Workflows: `06` §3.

---

## 1. Entornos

| Entorno | Servicios | Notas |
|---|---|---|
| Local | Docker Compose: `api`, `n8n`, `db`, `mailpit` (+ `minio` opcional) | Datos ficticios; `.env` fuera de Git; n8n envía a Mailpit |
| Producción | API en Render, base en Neon, n8n en Northflank, archivos en R2, sitio y paneles en Hostinger | Mismo despliegue desde la Fase 2; hasta la aceptación (Fase 6) solo datos ficticios hacia proveedores de IA gratuitos |

Migraciones Alembic antes de levantar la API; compatibles hacia atrás.

## 2. Servicios y límites que condicionan el diseño

| Servicio | Plan | Límite relevante | Consecuencia |
|---|---|---|---|
| Render | Free, Docker, 512 MB, 0,1 CPU | Se duerme tras 15 min sin tráfico (~1 min en despertar); **bloquea el SMTP saliente (465 y 587)**; disco efímero | La API no envía correo; n8n llama con timeout de 90 s y 3 intentos; `tick` cada 5 min la mantiene despierta en la ventana; un PDF a la vez |
| Neon | Free, 1 GB | 100 h de cómputo al mes; suspende la base tras 5 min de inactividad | Ventana operativa lunes–sábado 08:00–20:00; `/health` no toca la base |
| Northflank | Sandbox | Always-on; 2 servicios, 1 base de datos y 2 cron jobs | n8n corre allí con su propia base (4 workflows); no se usan los cron jobs de Northflank |
| Cloudflare R2 | Free, 10 GB | — | Comprobantes, contratos subidos y respaldos |
| Hostinger | Premium | Buzón SMTP del dominio, 200 correos/hora | Tope diario y lotes por debajo de ese límite |
| GitHub Actions | Free, 2.000 min/mes | — | CI y respaldo diario |
| cron-job.org / UptimeRobot | Free | — | Vigila fuera de la ventana operativa (`GET /health/automation`) |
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
- **Workflows:** Fase 2 entrega `dispatch_outbound`, `tick` y `error_notify` como JSON sin secretos; `daily` se agrega en Fase 5. Credenciales y activación: `n8n/README.md`.
- **Zona horaria:** `America/La_Paz`. **Purga:** ejecuciones a los 7 días.
- Verificación de salida a producción: un correo de prueba enviado por n8n con la credencial SMTP de Hostinger debe llegar (confirma que Northflank permite el puerto 465).

## 5. Variables de entorno

**API (Render)**

```
DATABASE_URL, JWT_SECRET, JWT_ACCESS_MINUTES=15, REFRESH_DAYS=14
ALLOWED_ORIGINS, PUBLIC_SITE_URL, PANEL_URL, API_URL
TURNSTILE_SECRET, SIGNING_SECRET
INTERNAL_API_KEY, N8N_WEBHOOK_BASE_URL, N8N_WEBHOOK_SECRET
GEMINI_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY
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

**GitHub Actions (secretos):** URL de la base para `pg_dump`, frase de cifrado del respaldo y credenciales de R2.

**Local:** copiar `.env.example` de la raíz a `.env`; Compose lee ese archivo y
reenvía `GEMINI_API_KEY`, `GROQ_API_KEY` y `OPENROUTER_API_KEY` únicamente a la
API. Las claves se pueden dejar vacías para usar FAQ y la respuesta de respaldo.
Para correr la API fuera de Compose no hay un `.env` aparte: ver `11` §4
(variables mínimas por `export`); el `.env.example` de la raíz es la única
referencia completa de variables del backend. Nunca
poner claves de IA en `frontend/.env` (`PUBLIC_*` se envía al navegador). La
plantilla `frontend/.env.example` apunta a `http://localhost:8000` para evitar
que las pruebas locales llamen a producción. El contenedor `n8n` usa `API_BASE_URL=http://api:8000`
y `INTERNAL_API_KEY` compartida con la API. Para el correo, crear en n8n una
credencial SMTP local dirigida al host `mailpit`, puerto `1025`, sin TLS ni
autenticación. Importar los workflows y asociar esa credencial antes de activarlos.

En el entorno local actualizado el 8 de diciembre de 2026, n8n tiene las tres
automatizaciones de Fase 2 activas (`dispatch_outbound`, `tick` y `error_notify`)
y las credenciales locales ya asociadas a la API y Mailpit. El propietario local es
`n8n@local.test`; su contraseña generada se conserva en `.local-n8n.env` (ignorado
por Git). `sender_accounts` contiene el remitente ficticio `emc@local.test` y
solo entrega correo a Mailpit; no debe reutilizarse para producción.

`docker compose down --volumes` también elimina la cuenta propietaria, los
workflows, las credenciales cifradas y la clave de cifrado guardados por n8n.
Después de un reinicio así, crea nuevamente el propietario, importa los tres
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
del administrador. El prompt, las FAQ y los modelos IA quedan configurados; las
plantillas quedan en borrador para revisión y publicación explícita por el
administrador. Si existe la cuenta legada `admin@local.test`, la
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
- Producción: SMTP de Hostinger desde n8n; `Reply-To` = correo público del ejecutivo; SPF, DKIM y DMARC del dominio verificados antes del primer envío; tope diario y calentamiento por cuenta (`sender_accounts`).

## 8. Respaldos y monitoreo

> **Decisión del dueño (9 de diciembre de 2026):** el respaldo se realiza de
> manera **manual desde el panel**; se omite la automatización de `pg_dump`/R2 y
> la restauración programada (`09` §17). El bloque siguiente queda como
> referencia de la opción automatizada, no como alcance de entrega.

- GitHub Actions: `pg_dump` diario, cifrado, a R2; retención 14–30 días (`06` AF-11).
- Restauración probada antes del lanzamiento y luego mensual en una rama temporal de Neon.
- Alertas al administrador (panel y correo) si n8n se detiene, la cola de envíos se atrasa, una cuenta de envío falla, se agota un proveedor de IA o el respaldo supera 26 horas.
- Prueba de carga (k6 o Locust): 1 administrador, 4 ejecutivos y ~50 visitantes simultáneos, con foco en el bloqueo concurrente.

## 9. Lista de verificación antes de producción

- [ ] Cookie del refresh token funciona entre `panel.dominio` y `api.dominio`.
- [ ] La API despierta y responde a n8n dentro de 90 s.
- [ ] Correo de prueba enviado por n8n con la credencial SMTP de Hostinger.
- [ ] `/v1/internal/*` responde 401 sin `X-Internal-Key`.
- [ ] Webhook perdido: el mensaje sale en la siguiente ejecución programada.
- [ ] Respaldo diario en R2 y restauración probada en Neon.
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
En la ejecución local del 6 de diciembre de 2026, la suite completa tardó 52,07 s (77 pruebas aprobadas); el tiempo puede variar según el equipo.

La base de pruebas **no** es el contenedor `db` de Docker Compose de §1: ese es el
entorno de desarrollo con datos ficticios. Conviene una base aparte para poder
ejecutar la suite mientras el entorno local está levantado.
