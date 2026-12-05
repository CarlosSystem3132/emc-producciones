"""Aplicación FastAPI de la Plataforma Comercial EMC.

Punto de entrada: `uvicorn app.main:app`. La lógica de negocio vive en la API
(`docs/02` §1.1); n8n solo orquesta. Errores en `application/problem+json`
(`docs/04` §6).
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import auth, health, internal
from app.api.admin import router as admin_router
from app.api.exec import router as exec_router
from app.config import get_settings
from app.errors import ProblemError, http_exception_handler


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="API Plataforma Comercial EMC — Expo El Alto 2027",
        version="0.2.0",
        docs_url="/docs",
        redoc_url=None,
    )
    if settings.allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.allowed_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Internal-Key"],
        )

    application.add_exception_handler(ProblemError, http_exception_handler)
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, http_exception_handler)

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(internal.router)
    application.include_router(admin_router)
    application.include_router(exec_router)
    return application


app = create_app()
