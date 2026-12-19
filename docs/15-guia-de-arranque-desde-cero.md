# Guía de arranque desde cero

## Plataforma Comercial EMC · Expo Inmobiliaria y Construcción EMC El Alto 2027

**Fecha:** 19 de diciembre de 2026 · **Alcance:** levantar el proyecto desde una
computadora limpia (local) y desplegarlo completo (producción).

Esta guía es operativa: cada paso indica **dónde entrar, qué presionar y qué
copiar**. La arquitectura está en `docs/02`, los servicios y sus límites en
`docs/08` y las versiones exactas en `docs/10`. Donde una pantalla de un
servicio externo cambie de nombre, el orden de los pasos se mantiene.

Convenciones:

- Bloques ` ```bash ` se ejecutan en una terminal (Linux/macOS). El equivalente
  en Windows (PowerShell) se indica solo cuando cambia el comando.
- 🔑 = valor secreto que se genera y **no se sube a Git**.
- ⚠️ = paso que no se puede saltar.

---

## 1. Requisitos en tu computadora

| Herramienta | Versión | Cómo verificar | Cómo instalarla |
|---|---|---|---|
| Docker Desktop (o Docker Engine + Compose) | reciente | `docker --version` y `docker compose version` | [docs.docker.com/get-docker](https://docs.docker.com/get-docker/) — abrir el instalador, aceptar, reiniciar si pide |
| Git | reciente | `git --version` | [git-scm.com/downloads](https://git-scm.com/downloads) |
| Node.js | 22.x LTS | `node --version` (debe empezar por `v22`) | [nodejs.org](https://nodejs.org/) — descargar el instalador LTS, «Next» en todo |
| npm | viene con Node | `npm --version` | — |
| Python (opcional, solo para correr la API fuera de Docker) | 3.12.x | `python3 --version` | [python.org](https://www.python.org/downloads/) |
| PowerShell 7 (solo Windows) | reciente | `pwsh --version` | [aka.ms/powershell](https://aka.ms/powershell) |

En Windows, abrir **Docker Desktop** desde el menú Inicio y esperar a que el
icono de la barra de tareas deje de girar («Engine running»).

## 2. Obtener el código

```bash
git clone https://github.com/CarlosSystem3132/emc-producciones.git
cd emc-producciones
```

Estructura que debe verse: `backend/`, `frontend/`, `docs/`, `n8n/`,
`templates/`, `docker-compose.yml`, `.env.example`, `render.yaml`.

## 3. Variables de entorno (obligatorio antes de levantar nada)

```bash
cp .env.example .env
```

En Windows (PowerShell): `Copy-Item .env.example .env`

Abrir `.env` con un editor (VS Code: `code .env`) y completar **al menos** estas
tres variables, que sin ellas la API no arranca:

| Variable | Qué es | De dónde sale el valor |
|---|---|---|
| `DATABASE_URL` | URL de la base de datos | En local **no tocar**: el valor del ejemplo apunta al contenedor `db` |
| `JWT_SECRET` | 🔑 Firma de los tokens de acceso | Se genera: ver comando de abajo |
| `INTERNAL_API_KEY` | 🔑 Clave que usan n8n y los Cron para llamar a `/v1/internal/*` | Se genera igual; debe coincidir luego en n8n y Northflank |

Generar claves (en la terminal):

```bash
openssl rand -hex 32        # ejecutar tres veces: JWT_SECRET, INTERNAL_API_KEY, N8N_WEBHOOK_SECRET
```

En Windows sin `openssl`, usar Python:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Pegar cada resultado **sin comillas** en la variable correspondiente de `.env`.
Otras variables que se completan más adelante (Turnstile, firma de enlaces):
`TURNSTILE_SECRET`, `SIGNING_SECRET`, `PUBLIC_TURNSTILE_SITE_KEY`. El resto
dejarse los valores del ejemplo.

> `.env` está en `.gitignore`: nunca se sube a Git. Las credenciales de correo
> viven solo en n8n, jamás en este archivo (`AGENTS.md` regla 10).

## 4. Levantar el entorno local con Docker

```bash
docker compose up -d --build db mailpit api n8n
```

PowerShell: el mismo comando. La primera vez tarda varios minutos (descarga
imágenes y compila la API).

Qué se está levantando:

| Servicio | URL | Para qué sirve |
|---|---|---|
| API | `http://localhost:8000` | Backend FastAPI; aplica las migraciones solas al arrancar |
| Swagger | `http://localhost:8000/docs` | Documentación interactiva de la API |
| PostgreSQL | `localhost:5432` | Base de desarrollo (`emc` / `emc` / `emc_local`) |
| Mailpit | `http://localhost:8025` | Bandeja de correo de desarrollo (SMTP en `localhost:1025`) |
| n8n | `http://localhost:5678` | Automatización de correo |

**Comprobar que la API está sana:**

```bash
curl http://localhost:8000/health     # debe responder {"status":"ok"} sin tocar la base
curl http://localhost:8000/ready      # comprueba además la conexión a la base
```

En Windows: abrir las URLs en el navegador.

Ver los logs si algo falla: `docker compose logs -f api` (salir con `Ctrl+C`).

## 5. Migraciones de base de datos

En el camino normal **no hay que hacer nada**: la imagen de la API ejecuta
`alembic upgrade head` antes de arrancar Uvicorn.

Comandos útiles (desde la raíz del repositorio):

```bash
docker compose exec api alembic current              # migración aplicada
docker compose exec api alembic upgrade head          # aplicar pendientes a mano
docker compose exec api alembic history               # historial completo
docker compose exec api alembic revision --autogenerate -m "descripcion"
```

Tras un `--autogenerate`: **abrir el archivo creado** en
`backend/alembic/versions/`, revisarlo (no captura índices parciales ni `CHECK`
con exactitud) y ejecutar `docker compose exec api alembic upgrade head`.

Reglas del proyecto (`docs/11` §5): las migraciones aplicadas **nunca se
editan**; se crea una nueva. El orden de revisiones es lineal (`0001`…`0017`).

## 6. Sembrar datos de desarrollo (una sola vez)

Después de que la API haya arrancado:

```bash
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local
```

- Pide las contraseñas de las cuentas sin mostrarlas en pantalla. Para no usar
  el prompt, definir antes `LOCAL_ADMIN_PASSWORD`,
  `LOCAL_EXECUTIVE_1_PASSWORD` y `LOCAL_EXECUTIVE_2_PASSWORD` en `.env` y
  recrear la API (`docker compose up -d --force-recreate api`).
- ⚠️ `EMC_ALLOW_LOCAL_SEED=1` es obligatorio: es la barrera para no pisar datos
  de producción.

Qué crea: el administrador `admin123@emc.com`, dos ejecutivos
(`hebron.hernan@gmail.com`, `Camachoarauzyemily@gmail.com`), el catálogo de 52
stands y zonas, los paquetes Oro/Platino/Diamante, rubros, preguntas frecuentes
del chat, plantillas EXPOINCO en borrador y un remitente de prueba que solo
entrega a Mailpit. No crea empresas.

Solo catálogo, sin usuarios: `python -m scripts.seed_local --catalog-only`.

## 7. Frontend local

```bash
cd frontend
cp .env.example .env        # Windows: Copy-Item .env.example .env
npm install
npm run dev
```

| Página | URL |
|---|---|
| Sitio público | `http://localhost:4321` |
| Panel (login por rol) | `http://localhost:4321/panel/` |

`frontend/.env` solo lleva variables `PUBLIC_*` (se incrustan en el build; **nunca
secretos**): `PUBLIC_API_URL=http://localhost:8000`, y más adelante
`PUBLIC_TURNSTILE_SITE_KEY` y `PUBLIC_PRIVACY_URL`.

Entrar al panel con `admin123@emc.com` y la contraseña definida en la semilla.

## 8. n8n en local (correo de desarrollo)

1. Abrir `http://localhost:5678` → crear la cuenta propietaria (correo y
   contraseña propios; n8n las guarda cifradas).
2. Menú lateral → **Credentials** → botón **Add credential** → buscar **SMTP** →
   **Continue**. Rellenar:
   - **Host**: `mailpit`
   - **Port**: `1025`
   - **User / Password**: vacíos
   - **SSL/TLS**: desactivado
   - Guardar con el nombre **`EMC SMTP`** (el nombre debe coincidir con el campo
   `n8n_credential` de la cuenta de envío en el panel).
3. Volver a **Credentials** → **Add credential** → **Header Auth** → rellenar
   - **Name**: `X-Webhook-Secret`
   - **Value**: el mismo valor de `N8N_WEBHOOK_SECRET` de `.env`
   - Guardar como **`EMC Webhook Secret`**.
4. **Credentials** → **Add credential** → **HTTP Header Auth** (para llamar a la
   API): **Name** `X-Internal-Key`, **Value** el de `INTERNAL_API_KEY` de `.env`,
   guardar como **`EMC Internal API`**.
5. **Workflows** → botón **Import from File** (o el menú con los tres puntos →
   *Import from File*) → seleccionar `n8n/workflows/dispatch_outbound.json` de la
   carpeta del repositorio. Repetir con `ingest_inbound.json` y `error_notify.json`.
6. En cada workflow importado: abrirlo → en cada nodo que pida credencial,
   seleccionar la creada en los pasos 2–4 → **Save** → activar con el interruptor
   **Inactive → Active** (esquina superior derecha).
7. **Probar el envío**: crear en el panel un mensaje (por ejemplo «Enviar correo
   de prueba» en Configuración → Cuentas de envío, o generar un documento y
   «Enviar por correo»). Abrir `http://localhost:8025`: el correo debe aparecer
   en Mailpit.

En local, `tick` y `daily` **no** se programan: se invocan a mano contra la API
(ver §12).

## 9. Pruebas y calidad

Base de pruebas aislada (puerto 55432; nunca usar la base de desarrollo):

```bash
docker compose --profile testing up -d test-db
docker compose --profile testing run --rm test-runner     # suite completa dentro de Docker
```

O desde el host, con un entorno virtual de Python 3.12:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
export DATABASE_URL=postgresql+asyncpg://emc:emc@127.0.0.1:55432/emc_test   # Windows: $env:DATABASE_URL = "..."
python -m pytest                # suite completa
python -m ruff check .          # estilo
python -m mypy .                # tipos estrictos
```

---

# 10. Producción, paso a paso y servicio por servicio

Orden recomendado: **GitHub → Neon → Render → Northflank → Hostinger →
Cloudflare (R2 y Turnstile) → Sentry → vigilancia**. Los valores que se van
obteniendo se anotan en una lista de trabajo (no en el repositorio) hasta
copiarlos en las pantallas que se indican.

## 10.1 GitHub (alojar el código)

1. Entrar a `https://github.com` e iniciar sesión (crear cuenta si no existe:
   **Sign up** → correo, contraseña, usuario).
2. Botón **+** (esquina superior derecha) → **New repository**.
3. Rellenar: *Repository name* `emc-producciones`; elegir **Private**; desmarcar
   «Add a README»; botón **Create repository**.
4. GitHub muestra la URL del repositorio. Copiarla y, en la terminal del
   proyecto:

```bash
git remote set-url origin https://github.com/<tu-usuario>/emc-producciones.git
git push -u origin main
```

5. Refrescar la página del repositorio: deben verse `backend/`, `frontend/`,
   `docs/`, etc.

## 10.2 Neon (base de datos PostgreSQL 16)

1. Entrar a `https://console.neon.tech` → **Sign up** (se puede usar la cuenta
   de Google/GitHub).
2. **Create project** (o *Add project*): *Name* `emc-expo-2027`, *PostgreSQL
   version* **16**, *Region* la más cercana a Bolivia (por ejemplo
   `AWS us-east-2`); **Create project**.
3. En la pantalla del proyecto, buscar el widget **Connection Details** (panel
   derecho). Seleccionar **Direct connection** (no *Pooled*): aparece una cadena
   tipo `postgresql://neondb_owner:AbC123@ep-xxxxxxx.us-east-2.aws.neon.tech/neondb?sslmode=require`.
4. Botón **Copy** junto a la cadena. Pegarla en la lista de trabajo y convertirla
   al formato que usa el proyecto (agregar `+asyncpg` y conservar `sslmode`):

```
postgresql+asyncpg://neondb_owner:AbC123@ep-xxxxxxx.us-east-2.aws.neon.tech/neondb?sslmode=require
```

   Este valor es el `DATABASE_URL` de producción.
5. Anotar también el **rol** (`neondb_owner`) y la **base** (`neondb`): los pedirá
   n8n en §10.4.
6. En el menú del proyecto → **Settings** → **Compute**: dejar activo el *scale
   to zero* o desactivarlo si se quiere que la base no duerma (ver `docs/08` §2
   sobre el límite de horas de cómputo del plan gratuito).

## 10.3 Render (la API)

1. Entrar a `https://dashboard.render.com` → **Get Started for Free** →
   **Sign up with GitHub** (autorizar a Render a ver el repositorio; si el repo
   es privado, elegir *Only select repositories* → `emc-producciones`).
2. **New +** → **Web Service** → elegir el repositorio `emc-producciones` →
   **Connect**.
3. En la pantalla de configuración:
   - *Name*: `emc-api`.
   - *Language*: **Docker** (Render detecta `render.yaml` de la raíz; si ofrece
     *Apply render.yaml*, aceptar).
   - *Dockerfile Path*: `backend/Dockerfile` (el contexto es la raíz del repo,
     necesario para copiar los layouts PDF).
   - *Health Check Path*: `/health`.
   - *Plan*: **Free**.
4. Sección **Environment** → botón **Add Environment Variable**, una por una
   (los valores salen de la lista de trabajo):

| Key | Value |
|---|---|
| `DATABASE_URL` | la cadena de Neon (§10.2) |
| `JWT_SECRET` | 🔑 generado en §3 (distinto al local) |
| `INTERNAL_API_KEY` | 🔑 generado en §3 (se reutiliza en Northflank) |
| `ALLOWED_ORIGINS` | `https://tudominio.com,https://panel.tudominio.com` |
| `PUBLIC_SITE_URL` | `https://tudominio.com` |
| `PANEL_URL` | `https://panel.tudominio.com` |
| `API_URL` | `https://api.tudominio.com` |
| `SIGNING_SECRET` | 🔑 generado con `openssl rand -hex 32` |
| `TZ` | `America/La_Paz` |
| `REFRESH_COOKIE_SECURE` | `true` |
| `REFRESH_COOKIE_SAMESITE` | `none` (necesario para que la cookie funcione entre `panel.` y `api.`) |
| `SENTRY_DSN` | (dejar vacío hasta §10.7) |

5. Botón **Create Web Service**. Render compila el Dockerfile y despliega; al
   terminar muestra una URL tipo `emc-api.onrender.com`.
6. Comprobar: abrir `https://emc-api.onrender.com/health` (debe responder
   `{"status":"ok"}`).
7. **Dominio propio**: pestaña **Settings** → *Custom Domains* → **Add Custom
   Domain** → escribir `api.tudominio.com` → **Save**. Render muestra los
   registros DNS que hay que crear en Hostinger (§10.5): normalmente un **CNAME**
   `api` → `emc-api.onrender.com`.
8. Las migraciones se aplican solas en cada arranque; para verlo: pestaña
   **Logs** → buscar la línea `alembic upgrade head` al iniciar.

## 10.4 Northflank (n8n + Cron de tareas)

### 10.4.1 Proyecto y servicios

1. Entrar a `https://app.northflank.com` → **Sign up** (GitHub o correo).
2. **Create project** → nombre `emc-automatizacion` → **Create project**.
3. En el proyecto → **Create service** → tipo **PostgreSQL** (plan *Sandbox*) →
   nombre `n8n-db` → **Create**. Al terminar, abrir el servicio → pestaña
   **Details** → copiar *Host*, *Port*, *Database*, *User*, *Password* (van a la
   lista de trabajo; son los `DB_POSTGRESDB_*` de n8n).
4. **Create service** → tipo **Deployment** (o *Service*) → nombre `n8n` →
   *Source*: **Docker image** → escribir `n8nio/n8n:3.4.3` → plan *Sandbox* →
   *Ports*: añadir el puerto **5678** (HTTP) → **Create service**.
5. En la pestaña **Environment** del servicio `n8n` → **Add variable**, una por
   una:

| Key | Value |
|---|---|
| `DB_TYPE` | `postgresdb` |
| `DB_POSTGRESDB_HOST` | host copiado en el paso 3 |
| `DB_POSTGRESDB_PORT` | puerto copiado (5432) |
| `DB_POSTGRESDB_DATABASE` | base copiada (`n8n` o la que muestre) |
| `DB_POSTGRESDB_USER` | usuario copiado |
| `DB_POSTGRESDB_PASSWORD` | 🔑 contraseña copiada |
| `N8N_ENCRYPTION_KEY` | 🔑 `openssl rand -hex 32` (si se pierde, las credenciales cifradas no se pueden recuperar) |
| `N8N_HOST` | el dominio/URL pública de n8n (la asigna Northflank) |
| `N8N_PROTOCOL` | `https` |
| `WEBHOOK_URL` | `https://<url-de-n8n>/` |
| `GENERIC_TIMEZONE` | `America/La_Paz` |
| `TZ` | `America/La_Paz` |
| `EXECUTIONS_DATA_PRUNE` | `true` |
| `EXECUTIONS_DATA_MAX_AGE` | `168` |
| `API_BASE_URL` | `https://api.tudominio.com` |
| `INTERNAL_API_KEY` | el mismo `INTERNAL_API_KEY` de Render |
| `N8N_WEBHOOK_SECRET` | el mismo `N8N_WEBHOOK_SECRET` de Render (paso 3.10.3) |

6. Guardar y esperar el despliegue. Abrir la URL pública de n8n: debe cargar la
   pantalla de creación de cuenta.

### 10.4.2 Credenciales y workflows de n8n

1. Crear la cuenta propietaria de n8n (correo del administrador de EMC).
2. **Credentials → Add credential → SMTP** → **Continue**:
   - *Host*: `smtp.hostinger.com`
   - *Port*: `465`
   - *User*: `ventas@expoinmobiliariayconstruccion.com`
   - *Password*: 🔑 contraseña de la cuenta de correo creada en §10.5
   - *SSL/TLS*: activado
   - Guardar como **`EMC SMTP`**.
3. **Credentials → Add credential → IMAP**:
   - *Host*: `imap.hostinger.com`
   - *Port*: `993`
   - *User* / *Password*: los mismos del buzón central
   - *SSL/TLS*: activado
   - Guardar como **`EMC IMAP`**.
4. **Credentials → Add credential → Header Auth** (dos veces, como en §8):
   `X-Internal-Key` → valor de `INTERNAL_API_KEY` (guardar **`EMC Internal API`**)
   y `X-Webhook-Secret` → valor de `N8N_WEBHOOK_SECRET` (guardar
   **`EMC Webhook Secret`**).
5. **Workflows → Import from File** con `n8n/workflows/dispatch_outbound.json`,
   `ingest_inbound.json` y `error_notify.json` (se descargan del repositorio).
   Asignar a cada nodo su credencial, guardar y activar cada workflow.
6. Comprobar: desde el panel, «Enviar correo de prueba» en Cuentas de envío; el
   mensaje debe llegar al buzón real.

### 10.4.3 Los dos Cron Jobs (⚠️ paso crítico)

Son los que ejecutan `tick` (cada minuto) y `daily` (08:00) contra la API
(`docs/12` DEC-12). Sin ellos **no se liberan los stands vencidos**.

1. Dentro del mismo proyecto → **Create job** (o *Add job* → *Cron job*):
   - *Name*: `emc-automation-tick`.
   - *Source*: **Docker image** → `curlimages/curl:8.10.1`.
   - *Command*:

     ```
     -sS -X POST https://api.tudominio.com/v1/internal/automation/tick -H "X-Internal-Key: TU_INTERNAL_API_KEY" --max-time 90
     ```

   - *Schedule*: `* * * * *` (cada minuto), zona horaria `America/La_Paz`.
   - *Retry*: 3 intentos con pausa de 30 s.
   - **Create** y activar el *schedule*.
2. Repetir para `emc-automation-daily`:
   - *Command*:

     ```
     -sS -X POST https://api.tudominio.com/v1/internal/automation/daily -H "X-Internal-Key: TU_INTERNAL_API_KEY" --max-time 90
     ```

   - *Schedule*: `0 8 * * 1-6` (08:00 de lunes a sábado, `America/La_Paz`).
3. Verificar: en Northflank → pestaña **Runs** del job → cada ejecución debe
   terminar en verde; y en el panel, la tarjeta de salud de automatización no
   debe marcar «Cron atrasado».

## 10.5 Hostinger (dominio, sitio, panel y correo)

### 10.5.1 Dominio y DNS

1. Entrar a `https://hpanel.hostinger.com` con la cuenta del cliente (si el
   dominio está en otra empresa, el paso de DNS se hace allí).
2. Menú **Dominios** → seleccionar el dominio → **DNS / Nameservers** →
   **Registros DNS** → **Añadir registro**:
   - **A** · *Name* `api` · *Points to* la IP o, mejor, **CNAME** `api` →
     `emc-api.onrender.com` (lo que muestre Render en *Custom Domains*).
   - **CNAME** · *Name* `panel` → destino del hosting web donde se suba el build
     (Hostinger lo indica al crear el dominio de subida).
   - **CNAME** · *Name* `www` o **A** para la raíz, según el sitio que se publique.
3. Esperar la propagación (minutos) y comprobar con
   `curl https://api.tudominio.com/health`.

### 10.5.2 Sitio y panel (build de Astro)

1. En la computadora: `cd frontend && npm run build` → se genera `frontend/dist/`.
2. En Hostinger → **Sitio web** → **Administrador de archivos** (o *Gestor de
   archivos*) → entrar a la carpeta del dominio (`public_html`) → botón
   **Subir** → subir **el contenido** de `frontend/dist/` (no la carpeta entera).
3. La misma carpeta sirve el sitio público; el panel queda en `/panel/`
   (Astro genera `panel/index.html`).
4. ⚠️ Antes del build, `frontend/.env` debe tener `PUBLIC_API_URL=https://api.tudominio.com`
   (el valor se incrusta en el JavaScript y no cambia después).

### 10.5.3 Cuenta de correo central

1. hPanel → menú **Correos** → **Crear cuenta de correo**.
2. *Nombre de la cuenta*: `ventas` (queda
   `ventas@expoinmobiliariayconstruccion.com`) · *Contraseña*: 🔑 fuerte (se guarda
   en n8n, no en el repo) · **Crear**.
3. En la pantalla de la cuenta → **Configuración de cliente / Client settings**:
   copiar a la lista de trabajo:
   - *SMTP (saliente)*: `smtp.hostinger.com`, puerto **465**, SSL.
   - *IMAP (entrante)*: `imap.hostinger.com`, puerto **993**, SSL.
4. **Verificar SPF, DKIM y DMARC** (hPanel → *Correos* → *DNS / Registros* o
   *Advanced DNS*): deben existir registros TXT tipo
   `v=spf1 include:_spf.hostinger.com ~all`, un selector DKIM (`x._domainkey`)
   y `_dmarc` con `v=DMARC1; p=none; rua=mailto:...`. Hostinger los crea al
   activar el correo; si faltan, **Regenerar registros de correo** en esa misma
   pantalla.
5. Límite del plan Premium: 200 correos/hora — el sistema respeta tope diario y
   ventanas (`docs/08` §2).
6. En el panel del proyecto (sección **Configuración → Empresa**) registrar el
   remitente; en **Envíos → Cuentas de envío**, crear la cuenta con el correo
   anterior y el nombre de credencial `EMC SMTP` (así se enlaza con n8n).

## 10.6 Cloudflare R2 (archivos) y Turnstile (protección del formulario)

**R2:**

1. Entrar a `https://dash.cloudflare.com` → **Sign up** (crear cuenta si no
   existe) → menú lateral derecho **R2 Object Storage** → **Enable R2**
   (pide datos de facturación aunque el uso quede en el plan gratuito).
2. **Create bucket** → nombre `emc-expo-archivos` (minusculas, sin espacios) →
   **Create bucket**.
3. Menú **Manage R2 API Tokens** (o *Account R2 API Tokens*) → **Create API
   token** → *Permissions*: **Object Read & Write** → *Specify bucket*:
   `emc-expo-archivos` → **Create API Token**.
4. La pantalla muestra **Access Key ID** y **Secret Access Key** → botón **Copy**
   (⚠️ la clave secreta solo se ve una vez). Van a la lista de trabajo.
5. También se copia el **Endpoint** tipo
   `https://<account_id>.r2.cloudflarestorage.com`.
6. En Render (§10.3, *Environment*) añadir:

| Key | Value |
|---|---|
| `S3_ENDPOINT` | endpoint copiado |
| `S3_BUCKET` | `emc-expo-archivos` |
| `S3_KEY` | Access Key ID |
| `S3_SECRET` | 🔑 Secret Access Key |

**Turnstile (evita robots en el formulario público):**

1. En el mismo panel de Cloudflare → menú **Turnstile** → **Add site**.
2. *Site name*: `EMC Expo 2027` · *Domains*: `tudominio.com` (añadir también
   `localhost` si se quiere probar en local) → **Create**.
3. Se muestran **Site Key** y **Secret Key** → **Copy**.
4. En `frontend/.env`: `PUBLIC_TURNSTILE_SITE_KEY=<site key>` (se regenera el
   build). En Render: `TURNSTILE_SECRET=<secret key>`.
5. Con Turnstile activo, el formulario público solo se envía con el widget
   resuelto; en local, dejar `TURNSTILE_SECRET` vacío para probar sin widget.

## 10.7 Sentry (errores) y vigilancia externa

**Sentry (opcional, plan gratuito):**

1. `https://sentry.io` → **Sign up** (GitHub o correo) → **Create Project** →
   *Platform* **Python** → nombre `emc-api` → **Create Project**.
2. La pantalla de *Getting Started* muestra el **DSN** (una URL tipo
   `https://abc123@o123.ingest.sentry.io/456`) → **Copy**.
3. En Render → *Environment* → añadir `SENTRY_DSN` con ese valor. Sin esta
   variable la API no envía nada a Sentry (`docs/13` §12).

**Vigilancia del scheduler:**

1. `https://cron-job.org` → **Sign up** → **Create cronjob**.
2. *Title*: `EMC salud de automatización` · *URL*:
   `https://api.tudominio.com/health/automation` · *Schedule*: cada 5 minutos →
   **Create**.
3. En **Settings → Notifications** indicar el correo del administrador: avisará
   si la API responde 503 (Cron atrasado o cola de correo varada).

---

## 11. Configuración inicial del panel (una vez desplegado)

Entrar a `https://panel.tudominio.com` con el administrador y, en
**Configuración**:

1. **Empresa**: razón social, NIT, correo de envío, dirección, teléfono, logo y
   datos legales.
2. **Reservas** (⚠️ obligatorio antes de vender):
   - *Duración del bloqueo inicial*: 30 minutos (por defecto).
   - *Aviso de bloqueo*: 10 minutos antes.
   - *Máximo de stands por solicitud*: 3.
   - *Duración de negociación* (`negotiation.minutes`): **definir el plazo
     comercial aprobado por Dirección**. Sin este valor la API rechaza «Iniciar
     negociación» (`docs/12` DEC-01).
   - *Aviso de negociación*: 10 minutos antes.
3. **Precios**: moneda, precio base por m², beneficios básicos del stand, forma
   de pago, vigencia de propuestas y descuento máximo del ejecutivo.
4. **Horario**: zona horaria, días y horas laborales, ventana operativa del
   correo (por defecto lunes a sábado, 08:00–20:00).
5. **Evento**: nombre, fechas (21, 22 y 23 de abril de 2027), lugar y meta.
6. **Rubros** y **Textos legales**: revisar los cargados por la semilla.
7. **Plantillas**: revisar cada borrador EXPOINCO y pulsar **«Publicar versión»**
   (publicar = aprobar; hasta entonces ningún ejecutivo puede usarlas).
8. **Chat y FAQ**: revisar las preguntas frecuentes y el mensaje de respaldo.
9. **Ejecutivos**: crear/verificar las cuentas de los 4 ejecutivos con su
   WhatsApp (a ese número se deriva al cliente).

**Checklist final** (la lista completa está en `docs/08` §9):

- [ ] `https://api.tudominio.com/health` y `/ready` responden bien.
- [ ] Cookie de sesión funciona entre `panel.` y `api.` (entrar al panel,
      recargar y seguir dentro).
- [ ] `/v1/internal/automation/tick` responde 401 sin `X-Internal-Key`.
- [ ] Un correo de prueba sale desde n8n y llega al buzón real.
- [ ] El Cron `tick` de Northflank aparece con ejecuciones cada minuto.
- [ ] `negotiation.minutes` está definido.
- [ ] Se descarga un respaldo manual desde el panel (Respaldos).
- [ ] Solo hay datos ficticios hasta la aceptación (`docs/09` Fase 6).

## 12. Tareas programadas en local (sin Northflank)

En local no hay Cron: se disparan a mano con la clave interna:

```bash
curl -X POST http://localhost:8000/v1/internal/automation/tick \
  -H "X-Internal-Key: TU_INTERNAL_API_KEY"

curl -X POST http://localhost:8000/v1/internal/automation/daily \
  -H "X-Internal-Key: TU_INTERNAL_API_KEY"
```

Útil para probar los vencimientos de bloqueos y negociaciones.

## 13. Problemas comunes

| Síntoma | Causa / arreglo |
|---|---|
| `Faltan variables de entorno requeridas` al arrancar la API | Faltan `DATABASE_URL`, `JWT_SECRET` o `INTERNAL_API_KEY` en `.env` (§3) |
| `alembic` no conecta | `DATABASE_URL` mal escrita; en Compose el host es `db`, no `localhost` |
| 401 en `/v1/internal/*` | La `INTERNAL_API_KEY` de n8n o del Cron no coincide con la de la API |
| El correo no llega a Mailpit | El workflow de n8n no está activo o la credencial SMTP no apunta a `mailpit:1025` |
| Los stands no se liberan al vencer | El Cron `tick` de Northflank no está creado o su comando falla (revisar *Runs*) |
| WeasyPrint falla al generar PDF | Faltan Pango/Cairo en el entorno fuera de Docker (`docs/11` §4) |
| La suite borra datos | Se está usando la base `emc_local`: usar `test-db` (puerto 55432) |
| El seed se niega a ejecutar | Falta `EMC_ALLOW_LOCAL_SEED=1` |
| El chat responde «no puedo responder» | No hay coincidencia en FAQ: revisar **Chat y FAQ → Preguntas frecuentes** |
| La cookie de sesión no persiste entre `panel.` y `api.` | `REFRESH_COOKIE_SAMESITE=none` y `REFRESH_COOKIE_SECURE=true` en Render; los dos subdominios deben compartir dominio raíz |

## 14. Chuleta de comandos

```bash
# Entorno completo
docker compose up -d --build db mailpit api n8n

# Semilla local (una vez)
docker compose exec -it -e EMC_ALLOW_LOCAL_SEED=1 api python -m scripts.seed_local

# Migraciones
docker compose exec api alembic current
docker compose exec api alembic upgrade head

# Pruebas
docker compose --profile testing up -d test-db
docker compose --profile testing run --rm test-runner

# Frontend
cd frontend && npm install && npm run dev      # desarrollo
cd frontend && npm run build                   # producción (genera frontend/dist)

# Calidad (con el venv activo)
cd backend && ruff check . && mypy .

# Tareas programadas en local
curl -X POST http://localhost:8000/v1/internal/automation/tick -H "X-Internal-Key: TU_INTERNAL_API_KEY"
```
