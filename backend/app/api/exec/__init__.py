"""Rutas del panel del ejecutivo (`docs/04` §6.4)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.exec import leads, portfolio, stands

router = APIRouter()
router.include_router(portfolio.router)
router.include_router(leads.router)
router.include_router(stands.router)
