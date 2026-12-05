"""Rutas del panel de administrador (`docs/04` §6.3)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.admin import commercial, companies, inventory, users

router = APIRouter()
router.include_router(users.router)
router.include_router(inventory.router)
router.include_router(companies.router)
router.include_router(commercial.router)
