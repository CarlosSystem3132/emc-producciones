---
name: versiones-stack-emc-expo-2027
description: Versiones estables y fijadas (pins) del stack de la Plataforma Comercial EMC Expo El Alto 2027. Usar SIEMPRE estas versiones al generar código, Dockerfiles, requirements.txt, package.json, render.yaml y docker-compose.yml de este proyecto. Verificado el 4 de diciembre de 2026.
---

# Skill: Versiones del Stack — EMC Expo El Alto 2027

## Instrucciones para la IA

1. Al generar cualquier archivo de dependencias (`requirements.txt`, `pyproject.toml`, `package.json`, `package-lock.json`), usa EXACTAMENTE las versiones de este documento con pin exacto (`==` en Python, sin `^`/`~` en npm salvo indicación).
2. No actualices versiones por tu cuenta. Si una versión no está listada (pre-commit, structlog, argon2-cffi), usa la última menor estable de la serie indicada y márcala con un comentario `# TODO: fijar menor exacta`.
3. WeasyPrint debe ser 70.0 o superior (corrige CVE-2026-55073). Nunca generes código compatible con versiones anteriores.
4. La base de datos es PostgreSQL 16 (línea 16.x, actual 16.16). No generes SQL ni migraciones que requieran PostgreSQL 17+.
5. Python es 3.12: no uses sintaxis exclusiva de Python 3.13+.
6. Si detectas un conflicto entre estas versiones al generar código, detente y señálalo en lugar de cambiar versiones silenciosamente.

## Frontend (Astro + islas)

| Componente | Versión fijada | Package npm |
|---|---|---|
| Astro | 7.4.14 | `astro` |
| TypeScript | 7.0.2 | `typescript` |
| Tailwind CSS | 4.1.18 | `tailwindcss` |
| Preact | 11.2.0 | `preact` |
| Integración Preact | 6.1.12 | `@astrojs/preact` |
| React (alternativa) | 19.2.1 | `react`, `react-dom` |
| Integración React | 7.1.0 | `@astrojs/react` |

## Backend (FastAPI)

| Componente | Versión fijada | Package pip |
|---|---|---|
| Python | 3.12.x | (imagen base `python:3.12-slim`) |
| FastAPI | 0.163.1 | `fastapi` |
| Pydantic | 2.14.2 | `pydantic` |
| Uvicorn [standard] | 0.55.0 | `uvicorn[standard]` |
| SQLAlchemy | 2.1.6 | `sqlalchemy` (modo async) |
| asyncpg | 0.32.0 | `asyncpg` |
| Alembic | 1.20.1 | `alembic` |

## Datos y autenticación

| Componente | Versión fijada | Notas |
|---|---|---|
| PostgreSQL | 16.16 | Línea 16; extensiones requeridas: `pg_trgm`, `unaccent`, `citext`. |
| argon2-cffi | última 2.x | Hash Argon2id. `# TODO: fijar menor exacta` |

## Automatización, IA y documentos

| Componente | Versión fijada | Package pip / imagen |
|---|---|---|
| n8n (Community) | 3.4.3 | Imagen Docker `n8nio/n8n:3.4.3` en Northflank. |
| LiteLLM | 1.112.1 | `litellm` (router Gemini, Groq, OpenRouter). |
| Jinja2 | 3.1.6 | `jinja2` (usar SandboxedEnvironment para documentos). |
| WeasyPrint | 70.0 | `weasyprint`; requiere Pango/Cairo en el Dockerfile. |
| phonenumbers | 9.0.44 | `phonenumbers` |

## Calidad, observabilidad y contenedores

| Componente | Versión fijada | Package pip |
|---|---|---|
| pytest | 9.2.0 | `pytest` |
| httpx | 0.28.1 | `httpx` |
| Ruff | 0.17.3 | `ruff` |
| mypy | 2.4.1 | `mypy` |
| pre-commit | última 4.x | `pre-commit` · `# TODO: fijar menor exacta` |
| structlog | última 25.x | `structlog` (logs JSON) · `# TODO: fijar menor exacta` |
| sentry-sdk | 2.75.0 | `sentry-sdk` |
| Docker / Compose | v2.x | Producción en Render; Compose local (`api`, `n8n`, `db`, `mailpit`). |

## Bloques de referencia listos para copiar

### requirements.txt (backend)

```text
fastapi==0.163.1
pydantic==2.14.2
uvicorn[standard]==0.55.0
sqlalchemy==2.1.6
asyncpg==0.32.0
alembic==1.20.1
litellm==1.112.1
jinja2==3.1.6
weasyprint==70.0
phonenumbers==9.0.44
argon2-cffi  # TODO: fijar menor exacta (!=[~2.x])
pytest==9.2.0
httpx==0.28.1
ruff==0.17.3
mypy==2.4.1
pre-commit  # TODO: fijar menor exacta (!=[~4.x])
structlog  # TODO: fijar menor exacta (!=[~25.x])
sentry-sdk==2.75.0
```

### package.json (frontend, dependencias clave)

```json
{
  "dependencies": {
    "astro": "7.4.14",
    "typescript": "7.0.2",
    "tailwindcss": "4.1.18",
    "preact": "11.2.0",
    "@astrojs/preact": "6.1.12"
  }
}
```

### Dockerfile (referencia)

```dockerfile
FROM python:3.12-slim
# WeasyPrint 70.0 requiere Pango/Cairo:
# apt-get install -y libpango-1.0-0 libpangocairo-1.0-0 libcairo2
```

## Mantenimiento

- Revisar actualizaciones menores cada mes con Dependabot en GitHub Actions (FastAPI, Pydantic, n8n y LiteLLM cambian con frecuencia).
- Actualizar este documento en la misma entrega que cualquier cambio de versión (criterio de aceptación del plan v1.4).
