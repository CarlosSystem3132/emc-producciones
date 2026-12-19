---
name: versiones-stack-emc-expo-2027
description: Versiones estables y fijadas (pins) del stack de la Plataforma Comercial EMC Expo El Alto 2027. Usar SIEMPRE estas versiones al generar código, Dockerfiles, requirements.txt, package.json, render.yaml y docker-compose.yml de este proyecto. Verificado el 4 de diciembre de 2026 contra npm registry, PyPI y Docker Hub.
---

# Skill: Versiones del Stack — EMC Expo El Alto 2027

Versión del documento: 2 · 4 de diciembre de 2026 · Fuentes verificadas: `registry.npmjs.org`, `pypi.org`, `hub.docker.com`.

## Instrucciones para la IA

1. Al generar cualquier archivo de dependencias (`requirements.txt`, `pyproject.toml`, `package.json`, `package-lock.json`), usa EXACTAMENTE las versiones de este documento con pin exacto (`==` en Python, sin `^`/`~` en npm).
2. No actualices versiones por tu cuenta. Si una versión no está listada, se consulta al dueño antes de elegirla.
3. WeasyPrint debe ser 70.0 o superior (corrige CVE-2026-55073). Nunca generes código compatible con versiones anteriores.
4. La base de datos es PostgreSQL 16 (línea 16.x, actual 16.16). No generes SQL ni migraciones que requieran PostgreSQL 17+.
5. Python es 3.12: no uses sintaxis exclusiva de Python 3.13+. Node.js para builds del frontend es 22.x LTS.
6. Si detectas un conflicto entre estas versiones al generar código, detente y señálalo en lugar de cambiar versiones silenciosamente.
7. Las decisiones del dueño sobre versiones y librerías están en §0; si surge una decisión nueva, se registra ahí antes de usarla.

## 0. Decisiones del dueño (cerradas el 4 de diciembre de 2026)

| # | Decisión | Resolución |
|---|---|---|
| D1 | Motor de islas del frontend | **React** 19.3.1 + `@astrojs/react` 7.1.9. Se reutiliza el código `.tsx` existente. Preact queda descartado |
| D2 | Tailwind CSS | **Tailwind 4.3.5 solo en los paneles nuevos**; el sitio público conserva su CSS puro actual |
| D3 | `framer-motion` y `lucide-react` | **Mantener lo instalado** (`framer-motion` 12.43.0, `lucide-react` 0.475.0). Revisión de subida en Fase 5 |
| D4 | Cliente S3 para Cloudflare R2 | **`boto3` 1.44.18** (oficial, probado con R2, se ejecuta en hilo aparte desde la API async) |

## 1. Frontend (Astro + islas React) — verificado en npm

| Componente | Versión fijada | Package npm | Notas |
|---|---|---|---|
| Node.js | 22.x LTS | — | Builds en Hostinger/GitHub Actions |
| Astro | 7.4.14 | `astro` | Ya instalado en `frontend/` |
| TypeScript | 7.0.2 | `typescript` | Ya incluido en `frontend/package.json` (verificado el 19 de diciembre de 2026) |
| Tailwind CSS | 4.3.5 | `tailwindcss` | Solo en los paneles nuevos (decisión D2). La versión 1 de este documento decía 4.1.18 (desactualizada) |
| React | 19.3.1 | `react`, `react-dom` | Ya instalado; el `package-lock.json` lo resuelve (decisión D1) |
| Integración React | 7.1.9 | `@astrojs/react` | Ya instalado. La v1 decía 7.1.0 (desactualizada) |
| framer-motion | 12.43.0 | `framer-motion` | Instalado; se mantiene (decisión D3). Última disponible: 14.14.0 |
| lucide-react | 0.475.0 | `lucide-react` | Instalado; se mantiene (decisión D3). Última disponible: 1.87.0 |
| Prettier | 3.10.2 | `prettier` | Dev. Ya instalado |
| Prettier Astro | 1.1.2 | `prettier-plugin-astro` | Dev. Ya instalado |

## 2. Backend (FastAPI) — verificado en PyPI

| Componente | Versión fijada | Package pip |
|---|---|---|
| Python | 3.12.16 | Imagen base `python:3.12.16-slim` |
| FastAPI | 0.165.1 | `fastapi` |
| Pydantic | 2.14.4 | `pydantic` |
| Uvicorn [standard] | 0.55.0 | `uvicorn[standard]` |
| SQLAlchemy | 2.1.9 | `sqlalchemy[asyncio]` |
| greenlet | 3.5.6 | Requerido por SQLAlchemy asyncio |
| asyncpg | 0.32.0 | `asyncpg` |
| Alembic | 1.20.1 | `alembic` |

## 3. Datos y autenticación

| Componente | Versión fijada | Package / nota |
|---|---|---|
| PostgreSQL | 16.16 | Línea 16; extensiones: `pg_trgm`, `unaccent`, `citext`. Imagen local `postgres:16.16` |
| argon2-cffi | 25.1.0 | Hash Argon2id (resuelto el `TODO` de la v1) |
| PyJWT | 2.15.1 | JWT corto + refresh rotativo. No estaba documentado en la v1 |
| python-multipart | 0.0.34 | Formularios de FastAPI. No estaba documentado en la v1 |
| email-validator | 2.4.0 | `EmailStr` de Pydantic. No estaba documentado en la v1 |

## 4. Automatización y documentos

| Componente | Versión fijada | Package pip / imagen |
|---|---|---|
| n8n (Community) | 3.4.3 | Imagen Docker `n8nio/n8n:3.4.3` (verificada en Docker Hub). Disponible 3.5.3; no subir sin avisar al dueño. SMTP saliente (`dispatch_outbound`) e IMAP entrante (`ingest_inbound`); sin lógica de negocio |
| Jinja2 | 3.1.6 | `jinja2` (usar `SandboxedEnvironment` para documentos) |
| WeasyPrint | 70.0 | `weasyprint`; requiere Pango/Cairo en el Dockerfile |
| phonenumbers | 9.0.44 | `phonenumbers` |
| Cliente S3/R2 | 1.44.18 | `boto3` (decisión D4). Se ejecuta en hilo aparte (`anyio.to_thread`) desde la API async |

## 5. Calidad, observabilidad y contenedores

| Componente | Versión fijada | Package pip / imagen |
|---|---|---|
| pytest | 9.2.0 | `pytest` |
| pytest-asyncio | 1.5.0 | `pytest-asyncio` (pruebas async). No estaba documentado en la v1 |
| httpx | 0.29.0 | `httpx` (la v1 decía 0.28.1, desactualizada) |
| Ruff | 0.17.6 | `ruff` (la v1 decía 0.17.3) |
| mypy | 2.4.1 | `mypy` |
| pre-commit | 4.7.0 | `pre-commit` (resuelto el `TODO` de la v1) |
| structlog | 26.1.0 | `structlog` (logs JSON). La v1 decía «última 25.x»; la serie actual es 26.x |
| sentry-sdk | 3.0.2 | `sentry-sdk`. La v1 decía 2.75.0; existe la major 3.x y el backend aún no se escribe, se fija la major nueva |
| Docker | v2.x | Producción en Render; Compose local (`api`, `n8n`, `db`, `mailpit`) |
| Imágenes Docker fijadas | — | `python:3.12.16-slim`, `postgres:16.16`, `n8nio/n8n:3.4.3`, `axllent/mailpit:v1.34.1` |

## 6. Bloques de referencia listos para copiar

### requirements.txt (backend)

```text
fastapi==0.165.1
pydantic==2.14.4
uvicorn[standard]==0.55.0
sqlalchemy[asyncio]==2.1.9
greenlet==3.5.6
asyncpg==0.32.0
alembic==1.20.1
pyjwt==2.15.1
argon2-cffi==25.1.0
python-multipart==0.0.34
email-validator==2.4.0
jinja2==3.1.6
weasyprint==70.0
segno==1.6.6
phonenumbers==9.0.44
boto3==1.44.18
pytest==9.2.0
pytest-asyncio==1.5.0
httpx==0.29.0
ruff==0.17.6
mypy==2.4.1
pre-commit==4.7.0
structlog==26.1.0
sentry-sdk==3.0.2
```

### package.json (frontend, dependencias clave)

```json
{
  "dependencies": {
    "astro": "7.4.14",
    "react": "19.3.1",
    "react-dom": "19.3.1",
    "@astrojs/react": "7.1.9",
    "framer-motion": "12.43.0",
    "lucide-react": "0.475.0"
  },
  "devDependencies": {
    "typescript": "7.0.2",
    "prettier": "3.10.2",
    "prettier-plugin-astro": "1.1.2"
  }
}
```

Notas: sin `^`/`~`. Para los paneles nuevos se agrega `tailwindcss` 4.3.5 a `devDependencies` (decisión D2). No se sube `framer-motion` ni `lucide-react` hasta Fase 5 (decisión D3).

### Dockerfile (referencia)

```dockerfile
FROM python:3.12.16-slim
# WeasyPrint 70.0 requiere Pango/Cairo:
# apt-get install -y libpango-1.0-0 libpangocairo-1.0-0 libcairo2
```

### docker-compose.yml (imágenes de referencia)

```yaml
services:
  db: { image: postgres:16.16 }
  n8n: { image: n8nio/n8n:3.4.3 }
  mailpit: { image: axllent/mailpit:v1.34.1 }
```

## 7. Mantenimiento

- Revisar actualizaciones menores cada mes con Dependabot en GitHub Actions (FastAPI, Pydantic y n8n cambian con frecuencia).
- Actualizar este documento en la misma entrega que cualquier cambio de versión (criterio de aceptación del plan v1.4).
- Toda versión nueva se verifica contra el registry oficial (npm/PyPI/Docker Hub) antes de fijarla; nada de versiones «de memoria».

## 8. Historial

- **v2.1 (4 dic 2026):** el dueño cierra las decisiones D1–D4: React (Preact descartado), Tailwind solo en paneles, se mantienen `framer-motion` 12.43.0 y `lucide-react` 0.475.0, y se fija `boto3` 1.44.18 como cliente S3.
- **v2 (4 dic 2026):** verificación real contra registries. Corregidos pines inexistentes o desactualizados (`@astrojs/preact` 6.1.12 → 6.1.6; `httpx` 0.28.1 → 0.29.0; `ruff` 0.17.3 → 0.17.6; `structlog` 25.x → 26.1.0; `sentry-sdk` 2.75.0 → 3.0.2; `react` 19.2.1 → 19.3.1; `@astrojs/react` 7.1.0 → 7.1.9; `fastapi` 0.163.1 → 0.165.1; `pydantic` 2.14.2 → 2.14.4; `sqlalchemy` 2.1.6 → 2.1.9; `tailwindcss` 4.1.18 → 4.3.5). Resueltos los `TODO` (`argon2-cffi`, `pre-commit`, `structlog`). Agregados dependencias faltantes (`pyjwt`, `python-multipart`, `email-validator`, `pytest-asyncio`, imágenes Docker). Agregadas las decisiones pendientes D1–D4.
- **v1 (3 dic 2026):** versión inicial (con `TODO` y pines no verificados).


## 9. Nota operativa de arquitectura v1.5

Las versiones de runtime y dependencias de este documento se mantienen. Cambia únicamente el reparto de responsabilidades: Northflank Cron ejecuta `tick` cada minuto y `daily` a las 08:00 llamando a FastAPI; n8n realiza transporte SMTP/IMAP; FastAPI mantiene la lógica de expiración, asignación y correlación. No introducir un scheduler residente como dependencia crítica dentro de Render Free.
