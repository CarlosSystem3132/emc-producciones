"""Esquemas Pydantic del módulo `packages`."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.modules.packages.models import Package


class PackageBase(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    description: str | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, max_length=8)
    benefits: list[str] | None = None
    applies_to: str | None = Field(default=None, pattern="^(interior|exterior|ambos)$")
    active: bool | None = None
    sort_order: int | None = None


class PackageCreate(PackageBase):
    name: str = Field(max_length=80)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


def package_out(package: Package) -> dict[str, Any]:
    return {
        "id": package.id,
        "name": package.name,
        "description": package.description,
        "price": package.price,
        "currency": package.currency,
        "benefits": package.benefits,
        "applies_to": package.applies_to,
        "active": package.active,
        "sort_order": package.sort_order,
    }
