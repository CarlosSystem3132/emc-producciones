# Imagen de producción de la API (Render) — `docs/08` §3.
# WeasyPrint 70.0 requiere Pango/Cairo (`docs/10` §6).
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangocairo-1.0-0 \
        libcairo2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/api

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY templates/layouts/expoinco/ /srv/templates/layouts/expoinco/
ENV TEMPLATES_DIR=/srv/templates/layouts/expoinco

RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# Migraciones Alembic y luego Uvicorn (`docs/08` §3).
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
