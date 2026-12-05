"""Regla de precio (`docs/04` §1.8).

- Un paquete es individual: incluye el stand y reemplaza su precio; nunca se suman.
- `precio_lista = package.price` si hay paquete, `area_m2` por `price_per_m2` si no.
- El ejecutivo solo puede descontar hasta `discount.exec_max_pct`; sobre el
  tope solo el administrador."""


from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.packages.models import Package
from app.modules.settings import service as settings_service
from app.modules.stands.models import Stand


TWO_PLACES = Decimal("0.01")

ZERO_PRICES = Decimal("0")


def stand_list_price(stand: Stand) -> Decimal:
    return (stand.area_m2 * stand.price_per_m2).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def money_str(value: Decimal) -> str:
    """Formato canónico de dinero en `price_snapshot`: 2 decimales (`docs/04` §1)."""
    return str(value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP))


def package_applies(package: Package, stand: Stand) -> bool:
    return package.applies_to == "ambos" or package.applies_to == stand.type


def list_price(stand: Stand, package: Package | None) -> Decimal:
    if package is not None:
        if not package_applies(package, stand):
            raise ProblemError(422, "invalid_transition", reason="package_not_applicable")
        return package.price
    return stand_list_price(stand)


def resolve_prices(
    stand: Stand,
    package: Package | None,
    discount_pct: Decimal | None,
    final_price: Decimal | None,
    *,
    is_admin: bool,
    exec_max_pct: Decimal,
) -> tuple[Decimal, Decimal, Decimal, dict[str, Any]]:
    """Devuelve (precio_lista, precio_final, descuento_pct, snapshot).

    Se informa `discount_pct` o `final_price`; si se informan ambos, `final_price` manda.
    """
    base = list_price(stand, package)
    if base <= ZERO_PRICES:
        raise ProblemError(422, "validation_error", reason="non_positive_price")

    if final_price is not None:
        if final_price < ZERO_PRICES or final_price > base:
            raise ProblemError(422, "validation_error", reason="final_price_out_of_range")
        computed_discount = ((base - final_price) / base * 100).quantize(TWO_PLACES)
    elif discount_pct is not None:
        if discount_pct < ZERO_PRICES or discount_pct > 100:
            raise ProblemError(422, "validation_error", reason="discount_out_of_range")
        computed_discount = discount_pct.quantize(TWO_PLACES)
        final_price = (base * (1 - computed_discount / 100)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    else:
        computed_discount = ZERO_PRICES
        final_price = base

    if computed_discount > exec_max_pct and not is_admin:
        raise ProblemError(403, "discount_over_cap", cap=str(exec_max_pct))

    snapshot = {
        "stand_price": money_str(stand_list_price(stand)),
        "package_price": money_str(package.price) if package is not None else None,
        "applied_price": money_str(base),
        "final_price": money_str(final_price),
        "discount_pct": money_str(computed_discount),
        "currency": package.currency if package is not None else stand.currency,
    }
    return base, final_price, computed_discount, snapshot

async def exec_max_discount(db: AsyncSession) -> Decimal:
    value = await settings_service.get_numeric_setting(db, "discount.exec_max_pct", 0)
    return Decimal(str(value))
