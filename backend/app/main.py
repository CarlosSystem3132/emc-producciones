"""Aplicación FastAPI de la Plataforma Comercial EMC.

Punto de entrada: `uvicorn app.main:app`. La lógica de negocio vive en la API
(`docs/02` §1.1); n8n solo envía correo y comunica errores a la API. Los errores
usan `application/problem+json` (`docs/04` §6).

Los routers viven en `app/modules/<dominio>/router.py` y aquí se montan con el
prefijo de rol, de modo que la superficie de `docs/04` §6.3 (admin) y §6.4
(ejecutivo) no cambia.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import health
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import ProblemError, http_exception_handler
from app.modules.assignment.router import admin_router as assignment_admin
from app.modules.audit.router import admin_router as audit_admin
from app.modules.auth.router import router as auth_routes
from app.modules.backup.router import admin_router as backup_admin
from app.modules.backup.router import exec_router as backup_exec
from app.modules.chat.router import admin_router as chat_admin
from app.modules.chat.router import public_router as chat_public
from app.modules.companies.router import admin_router as companies_admin
from app.modules.companies.router import exec_router as companies_exec
from app.modules.dashboard.router import admin_router as dashboard_admin
from app.modules.dashboard.router import exec_router as dashboard_exec
from app.modules.documents.router import admin_router as documents_admin
from app.modules.documents.router import exec_router as documents_exec
from app.modules.duplicates.router import admin_router as duplicates_admin
from app.modules.faq.router import admin_router as faq_admin
from app.modules.files.router import admin_router as files_admin
from app.modules.files.router import exec_router as files_exec
from app.modules.imports.router import admin_router as imports_admin
from app.modules.imports.router import exec_router as imports_exec
from app.modules.internal.router import router as internal_routes
from app.modules.internal.scheduler import Scheduler
from app.modules.leads.router import admin_router as leads_admin
from app.modules.leads.router import exec_router as leads_exec
from app.modules.leads.router import public_router as leads_public
from app.modules.notifications.router import admin_router as notifications_admin
from app.modules.notifications.router import exec_router as notifications_exec
from app.modules.outbound.router import admin_router as outbound_admin
from app.modules.outbound.router import exec_router as outbound_exec
from app.modules.packages.router import admin_router as packages_admin
from app.modules.packages.router import public_router as packages_public
from app.modules.reports.router import admin_router as reports_admin
from app.modules.reports.router import exec_router as reports_exec
from app.modules.reservations.router import admin_router as reservations_admin
from app.modules.reservations.router import exec_router as reservations_exec
from app.modules.settings.router import admin_router as settings_admin
from app.modules.settings.router import public_router as settings_public
from app.modules.stands.router import admin_router as stands_admin
from app.modules.stands.router import exec_router as stands_exec
from app.modules.stands.router import public_router as stands_public
from app.modules.templates.router import admin_router as templates_admin
from app.modules.templates.router import exec_router as templates_exec
from app.modules.users.router import admin_router as users_admin
from app.modules.users.router import exec_router as users_exec

PUBLIC_ROUTERS = (
    stands_public,
    packages_public,
    settings_public,
    leads_public,
    chat_public,
)

ADMIN_ROUTERS = (
    users_admin,
    assignment_admin,
    stands_admin,
    packages_admin,
    companies_admin,
    imports_admin,
    duplicates_admin,
    leads_admin,
    reservations_admin,
    settings_admin,
    audit_admin,
    outbound_admin,
    templates_admin,
    documents_admin,
    faq_admin,
    chat_admin,
    notifications_admin,
    dashboard_admin,
    reports_admin,
    backup_admin,
    files_admin,
)

EXEC_ROUTERS = (
    users_exec,
    stands_exec,
    companies_exec,
    imports_exec,
    leads_exec,
    reservations_exec,
    templates_exec,
    documents_exec,
    notifications_exec,
    dashboard_exec,
    reports_exec,
    backup_exec,
    outbound_exec,
    files_exec,
)


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
        """Scheduler interno del backend (`docs/06` AF-02, `docs/09`).

        Dispara `tick` y `daily` dentro del contenedor de la API. Sin él, las
        tareas programadas no se ejecutan: n8n solo envía el correo (`docs/06` §3).
        """
        scheduler = Scheduler(get_sessionmaker(), enabled=settings.scheduler_enabled)
        scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    application = FastAPI(
        title="API Plataforma Comercial EMC — Expo El Alto 2027",
        version="0.2.0",
        docs_url="/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    if settings.allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Internal-Key", "Idempotency-Key"],
        )

    @application.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Cabeceras de seguridad (`docs/04` §8); HSTS solo cuando llega por HTTPS."""
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.scheme == "https":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    application.add_exception_handler(ProblemError, http_exception_handler)
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, http_exception_handler)

    application.include_router(health.router)
    application.include_router(auth_routes)
    application.include_router(internal_routes)
    for router in PUBLIC_ROUTERS:
        application.include_router(router)
    for router in ADMIN_ROUTERS:
        application.include_router(router)
    for router in EXEC_ROUTERS:
        application.include_router(router)
    return application


app = create_app()
