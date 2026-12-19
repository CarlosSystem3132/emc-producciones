# Guía de implementación

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.0 · 8 de diciembre de 2026

Guía práctica para levantar el proyecto en local, ejecutar migraciones, configurar
el entorno y desplegar. Los diseños de arquitectura y despliegue están en
`docs/02` y `docs/08`; aquí solo se documenta **cómo ejecutarlo paso a paso**.

---

## 1. Requisitos previos

| Herramienta | Versión | Uso |
|---|---|---|
| Docker Desktop (o Docker Engine + Compose) | reciente | Base de datos, API, n8n y Mailpit |
| Python | 3.12.x | API (solo si se trabaja fuera de Docker) |
| Node.js + npm | 20+ | Frontend Astro |
| Git | reciente | Repositorio |

En Windows los comprobaciones de esta guía usan **PowerShell**; en Linux/macOS,
**bash** (las diferencias se indican).

## 2. Estructura del repositorio

```
backend/          API FastAPI (app/, alembic/, tests/, scripts/)
frontend/         Sitio público y paneles (Astro + islas React)
templates/        Layouts EXPOINCO para los PDF (membrete, invitación, fuentes)
n8n/              Workflows exportados (sin credenciales)
design/           HTML de diseño original y prueba de render
tools/            Auditorías estáticas (imports, duplicados, rutas)
docs/             Documentación (01–11)
docs/informes/    Auditorías y reportes de validación (fechados)
.env.example      Variables del backend: Compose y API fuera de Docker (referencia completa)
frontend/.env.example  Solo variables `PUBLIC_*` del build de Astro (nunca secretos)
docker-compose.yml  Entorno local: db, test-db, api, n8n, mailpit
render.yaml       Despliegue de la API en Render
```

## 3. Arranque local con Docker (recomendado)

### 3.1 Levantar los servicios

Para Docker Compose, copiar el ejemplo de la raíz antes de levantar la API:

```powershell
Copy-Item .env.example .env
```

Las variables se definen en ese `.env` de la raíz; ninguna se agrega a
`frontend/.env` ni lleva prefijo `PUBLIC_`. Para ejecutar la API fuera de Docker
ver §4 (variables mínimas por `export`); el `.env.example` de la raíz es la única
referencia completa del backend y los hostnames de los servicios cambian
(`db` → `127.0.0.1`). Después de cambiar el `.env`, recrear la API para que
lea los valores:

```powershell
docker compose up -d --force-recreate api
```

El chat público es **solo preguntas frecuentes (sin IA)**: se gestionan en
**Chat y FAQ → Preguntas frecuentes** y, sin coincidencia, el chat ofrece
«Déjanos tus datos» y deriva al WhatsApp del ejecutivo.

```bash
# Desde la raíz del repositorio
docker compose up -d --build db mailpit api n8n
```

Servicios y puertos:

| Servicio | URL / puerto | Nota |
|---|---|---|
| API | `http://localhost:8000` | Aplica migraciones de Alembic al arrancar |
| Documentación OpenAPI | `http://localhost:8000/docs` | Swagger UI |
| Salud | `http://localhost:8000/health`, `/ready`, `/health/automation` | `health` no toca la base; `ready` sí |
| PostgreSQL | `localhost:5432` | usuario/contraseña/base: `emc` / `emc` / `emc_local` |
| Mailpit (correo de desarrollo) | `http://localhost:8025` | SMTP en `localhost:1025` |
| n8n | `http://localhost:5678` | Envío de correo (`dispatch_outbound`) |

La imagen de la API (`backend/Dockerfile`) ejecuta `alembic upgrade head` antes de
arrancar Uvicorn: **no hace falta correr las migraciones a mano** en el camino
normal.

### 3.2 Sembrar datos locales (una sola vez)

Después de que la API haya arrancado (migraciones aplicadas):

```bash
# bash
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api \
  python -m scripts.seed_local
```

```powershell
# PowerShell
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local
```

La semilla pide cada contraseña sin mostrarla por consola, o la toma de estas
variables locales:

- `LOCAL_ADMIN_PASSWORD`
- `LOCAL_EXECUTIVE_1_PASSWORD`
- `LOCAL_EXECUTIVE_2_PASSWORD`

`LOCAL_SEED_PASSWORD` se conserva como compatibilidad para asignar una misma
contraseña a ambos ejecutivos, pero para una instalación nueva se recomienda
definir contraseñas independientes.

Cuentas creadas:

| Correo | Rol |
|---|---|
| `admin123@emc.com` | administrador |
| `hebron.hernan@gmail.com` | ejecutivo |
| `Camachoarauzyemily@gmail.com` | ejecutivo |

También crea el catálogo oficial (52 stands, zonas, paquetes y rubros), datos de
configuración del evento, preguntas frecuentes, plantillas EXPOINCO en borrador
y un remitente ficticio `emc@local.test` que solo entrega a Mailpit. No crea empresas.
Opción `--catalog-only`: crea catálogo y configuración base sin usuarios.

> La semilla se niega a ejecutarse sin `EMC_ALLOW_LOCAL_SEED=1`: es una barrera
> para no pisar datos de producción por accidente.

### 3.3 Frontend

```powershell
Copy-Item frontend/.env.example frontend/.env   # Linux/macOS: cp frontend/.env.example frontend/.env
Set-Location frontend                            # Linux/macOS: cd frontend
npm install
npm run dev
```

| Página | URL |
|---|---|
| Sitio público | `http://localhost:4321` |
| Panel (login por rol) | `http://localhost:4321/panel/` |

`frontend/.env` (variables públicas del build, **nunca secretos**):

```
PUBLIC_API_URL=http://localhost:8000
PUBLIC_TURNSTILE_SITE_KEY=
PUBLIC_PRIVACY_URL=
```

### 3.4 n8n en local

1. Abrir `http://localhost:5678` y crear la cuenta propietaria.
2. Crear una credencial **SMTP** apuntando al host `mailpit`, puerto `1025`, sin
   TLS ni autenticación.
3. Importar los workflows de `n8n/workflows/` (`dispatch_outbound` y
   `error_notify`) y asociarles esa credencial. Las tareas `tick` y `daily` no
   están en n8n ni en el proceso web: las ejecutan dos Cron Jobs de Northflank que llaman endpoints internos de FastAPI.
4. Activarlos. El correo sale de la API → `outbound_messages` → n8n → Mailpit.

La API llama a n8n en `N8N_WEBHOOK_BASE_URL` (en Compose: `http://n8n:5678/`) con
la cabecera `X-Webhook-Secret`; n8n llama a la API con `X-Internal-Key`. La clave
interna se toma de `INTERNAL_API_KEY`; si se cambia la clave del webhook, también
se actualiza su credencial Header Auth en n8n.

## 4. Entorno de desarrollo de la API sin Docker

Útil para iterar rápido con recarga automática. Requiere un PostgreSQL 16
disponible (por ejemplo, solo la base de Compose):

```bash
docker compose up -d db
cd backend
python -m venv .venv
# bash:  source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

export DATABASE_URL=postgresql+asyncpg://emc:emc@127.0.0.1:5432/emc_local
export JWT_SECRET=clave-local-de-pruebas-con-mas-de-treinta-y-dos-caracteres
export INTERNAL_API_KEY=solo-desarrollo-cambiar
# PowerShell: $env:DATABASE_URL = "..."; $env:JWT_SECRET = "..."; $env:INTERNAL_API_KEY = "..."

alembic upgrade head            # aplica migraciones
uvicorn app.main:app --reload --port 8000
```

Variables mínimas: `DATABASE_URL`, `JWT_SECRET`, `INTERNAL_API_KEY` (la API no
arranca sin ellas, ver §7). Para el render de PDF, WeasyPrint necesita las
librerías del sistema `libpango-1.0-0`, `libpangocairo-1.0-0` y `libcairo2`
(en Debian/Ubuntu: `apt-get install -y libpango-1.0-0 libpangocairo-1.0-0 libcairo2`).

## 5. Migraciones de base de datos (Alembic)

Las migraciones viven en `backend/alembic/versions/` y usan el motor async de la
aplicación. Se ejecutan **desde el directorio `backend/`** y toman la URL de la
base de la variable `DATABASE_URL`.

| Comando (en `backend/`) | Qué hace |
|---|---|
| `alembic upgrade head` | Aplica todas las migraciones pendientes (lo hace el contenedor al arrancar) |
| `alembic downgrade -1` | Retrocede una migración |
| `alembic downgrade base` | Retrocede todo |
| `alembic current` | Migración aplicada actualmente |
| `alembic history` | Historial completo |
| `alembic revision --autogenerate -m "descripcion"` | Genera una migración comparando modelos y base |
| `alembic upgrade <revision> --sql` | Emite el SQL sin ejecutarlo (para revisión) |

Equivalente dentro de Docker (sin instalar Python en el host):

```bash
docker compose exec api alembic current
docker compose exec api alembic upgrade head
docker compose exec api alembic revision --autogenerate -m "descripcion"
```

**Reglas del proyecto:**

- Las migraciones no se editan una vez aplicadas: se crea una nueva
  (`AGENTS.md`, estructura del código).
- Tras `--autogenerate`, **revisar el archivo generado** antes de aplicarlo
  (autogenerate no captura índices parciales ni CHECK con exactitud).
- El orden de revisiones está fijado (`0001`…`0017`); respetar `down_revision`.
- La base de pruebas aplica las migraciones al arrancar la suite, así que una
  migración rota se detecta en las pruebas.

## 6. Pruebas funcionales

La suite vive en `backend/tests/` y corre contra **PostgreSQL 16 real** (sin
SQLite ni dobles): la base de pruebas es `emc_test` y las pruebas hacen `TRUNCATE`
de las tablas en cada caso — **nunca usar la base de desarrollo**.

### 6.1 Con Docker (sin instalar nada)

```bash
# Base de pruebas aislada (puerto 55432)
docker compose --profile testing up -d test-db

# Opción A: ejecutar la suite dentro de un contenedor efímero
docker compose --profile testing run --rm test-runner

# Opción B: ejecutarla desde el host (con el venv del §4 activo)
cd backend
export DATABASE_URL=postgresql+asyncpg://emc:emc@127.0.0.1:55432/emc_test
python -m pytest                                     # toda la suite
python -m pytest tests/test_fase4_chat.py            # un archivo
python -m pytest tests/test_fase1_estados_stand.py -k bloqueo   # un caso
```

Requisitos de la base de pruebas: extensiones `citext`, `pg_trgm` y `unaccent`
(las migraciones las crean con `CREATE EXTENSION IF NOT EXISTS`; el rol debe
poder crearlas).

### 6.2 Pruebas de calidad estática

```bash
cd backend
ruff check .          # estilo y errores (configurado en pyproject.toml)
mypy .                # tipos estrictos
pre-commit run --all-files   # si se instala pre-commit
```

### 6.3 Frontend

```bash
cd frontend
npm run build     # genera Astro y compila las islas TSX para producción
npm run preview   # sirve el build
```

`npm run build` no sustituye un chequeo independiente de tipos TypeScript;
`package.json` no define un script de typecheck.

## 7. Configuración (variables de entorno)

Los secretos **solo** viven en variables de entorno: nunca en código, logs ni
prompts (`AGENTS.md` regla 10).

### 7.1 API — requeridas (no arranca sin ellas)

| Variable | Descripción | Local (Compose) |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://usuario:contraseña@host:5432/base` | `…@db:5432/emc_local` |
| `JWT_SECRET` | Firma de los tokens de acceso | valor de desarrollo |
| `INTERNAL_API_KEY` | Clave de `/v1/internal/*` (la usa n8n) | valor de desarrollo |

### 7.2 API — opcionales (con valores por omisión)

| Variable | Omisión | Descripción |
|---|---|---|
| `JWT_ACCESS_MINUTES` | 15 | Vigencia del token de acceso |
| `REFRESH_DAYS` | 14 | Vigencia del refresco |
| `REFRESH_COOKIE_NAME` | `emc_refresh` | Cookie httpOnly de refresco |
| `REFRESH_COOKIE_DOMAIN` | (vacío) | Dominio de la cookie |
| `REFRESH_COOKIE_SECURE` | `true` | `false` en local (HTTP) |
| `REFRESH_COOKIE_SAMESITE` | `lax` | `lax`/`strict`/`none` (Render usa `none` + `Secure`) |
| `ALLOWED_ORIGINS` | (vacío) | Orígenes CORS separados por coma |
| `PUBLIC_SITE_URL`, `PANEL_URL`, `API_URL` | (vacías) | URLs públicas (enlaces de correo, `wa.me`) |
| `TZ` | `America/La_Paz` | Zona horaria |
| `TURNSTILE_SECRET` | (vacío) | Cloudflare Turnstile; vacío = local sin Turnstile |
| `SIGNING_SECRET` | (vacío) | Firma de enlaces (constancias) |
| `TEMPLATES_DIR` | `templates/layouts/expoinco` | Layouts PDF (en el contenedor: `/srv/templates/layouts/expoinco`) |
| `N8N_WEBHOOK_BASE_URL` | (vacía) | Base de los webhooks a n8n (sin barra final) |
| `N8N_WEBHOOK_SECRET` | (vacía) | Cabecera `X-Webhook-Secret` hacia n8n |
| `S3_ENDPOINT`, `S3_BUCKET`, `S3_KEY`, `S3_SECRET` | (vacías) | Cloudflare R2; las usa el módulo `files`. Sin las cuatro, los archivos no se guardan |
| `SENTRY_DSN` | (vacía) | Sentry (`core/observability.py`, Fase 5): sin ella la captura queda deshabilitada y la API no envía telemetría a servicios externos |
| `LOCAL_SEED_PASSWORD`, `LOCAL_ADMIN_PASSWORD`, `LOCAL_EXECUTIVE_1_PASSWORD`, `LOCAL_EXECUTIVE_2_PASSWORD` | (vacías) | Solo semilla local (§3.2) |

### 7.3 n8n

```
N8N_ENCRYPTION_KEY, WEBHOOK_URL, N8N_HOST, N8N_PROTOCOL
DB_TYPE=postgresdb, DB_POSTGRESDB_* (base propia de n8n)
GENERIC_TIMEZONE=America/La_Paz, TZ=America/La_Paz
API_BASE_URL, INTERNAL_API_KEY, N8N_WEBHOOK_SECRET
```

Las credenciales SMTP e IMAP viven **solo en n8n** (producción: `smtp.hostinger.com:465` y servidor IMAP de Hostinger con el buzón central; local: Mailpit para SMTP y un buzón de prueba IMAP si se prueba ingreso). `From` y `Reply-To` son siempre el buzón EMC central.

### 7.4 Frontend

Solo variables `PUBLIC_*` (se incrustan en el build). No contienen secretos.

## 8. Despliegue (resumen)

El detalle está en `docs/08`; el orden recomendado:

1. **Neon** (PostgreSQL): crear base y copiar `DATABASE_URL`.
2. **Render** (API): conectar el repo; `render.yaml` ya define el servicio
   Docker, `healthCheckPath: /health` y las variables base. Añadir en el panel
   los secretos reales (§7). La imagen aplica migraciones al arrancar.
3. **Northflank** (n8n): desplegar con su base propia; importar
   `n8n/workflows/`; configurar credencial SMTP de Hostinger y activar.
4. **Cloudflare R2**: bucket y claves para archivos.
5. **Hostinger** (sitio y paneles): `npm run build` y publicar `frontend/dist/`;
   apuntar `PUBLIC_API_URL` al dominio de la API.
6. **Automatización crítica**: crear los dos Cron Jobs en Northflank (`tick` cada minuto y `daily` 08:00) según `docs/08` §11.
7. **Vigilancia**: `cron-job.org`/UptimeRobot contra `/health/automation` y último latido.

Checklist antes de producción: `docs/08` §9.

## 9. Problemas comunes

| Síntoma | Causa / arreglo |
|---|---|
| La API no arranca: «Faltan variables de entorno requeridas» | Faltan `DATABASE_URL`, `JWT_SECRET` o `INTERNAL_API_KEY` (§7.1) |
| `alembic` falla con error de conexión | `DATABASE_URL` mal puesta o la base no está arriba; en Compose usar el host `db`, no `localhost` |
| 401 en `/v1/internal/*` | `INTERNAL_API_KEY` de n8n distinta a la de la API |
| El correo no llega a Mailpit | El workflow de n8n no está activo o la credencial SMTP no apunta a `mailpit:1025` |
| WeasyPrint falla al renderizar PDF | Faltan Pango/Cairo (§4) |
| La suite falla al crear extensiones | El rol de la base de pruebas no puede `CREATE EXTENSION` |
| Las pruebas borran datos | Se está usando la base de desarrollo: usar `emc_test` (puerto `55432`) |
| El seed local se niega a ejecutar | Falta `EMC_ALLOW_LOCAL_SEED=1` |
| El chat responde «no puedo responder» | No hay coincidencia en las preguntas frecuentes: revisar «Chat y FAQ» → «Preguntas frecuentes» |

## 10. Comandos frecuentes (chuleta)

```bash
# Entorno completo
docker compose up -d --build db mailpit api n8n

# Semilla local
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local

# Migraciones
docker compose exec api alembic current
docker compose exec api alembic upgrade head

# Pruebas
docker compose --profile testing up -d test-db
docker compose --profile testing run --rm test-runner

# Frontend
cd frontend && npm install && npm run dev      # desarrollo
cd frontend && npm run build                   # producción

# Calidad
cd backend && ruff check . && mypy .
```


## 11. Configuración de automatización v1.5

### 11.1 Northflank Cron

Crear `emc-automation-tick` cada minuto y `emc-automation-daily` a las 08:00 de lunes a sábado en `America/La_Paz`. Ambos ejecutan HTTP POST a los endpoints `/v1/internal/automation/tick` y `/v1/internal/automation/daily`, respectivamente, con `X-Internal-Key`. Configurar timeout de 90 segundos y 3 intentos. No ejecutar estos cron jobs dentro del contenedor web de Render.

### 11.2 Parámetros de negocio

Antes de producción, ingresar en Configuración el plazo `negotiation.minutes` aprobado por Dirección. El backend debe impedir «Iniciar negociación» si el parámetro no existe o no es positivo. `negotiation.warning_minutes` vale 10 por defecto. El bloqueo inicial continúa con 30 minutos por defecto y aviso a los 20 minutos transcurridos.

### 11.3 Correo entrante

Crear en n8n la credencial IMAP del buzón central `ventas@expoinmobiliariayconstruccion.com`, activar `ingest_inbound` y probar una respuesta real a un correo enviado por EMC. Verificar que la API correlacione el `Message-ID` original, empresa, lead y ejecutivo. Un mensaje no correlacionado debe aparecer en la bandeja administrativa.
