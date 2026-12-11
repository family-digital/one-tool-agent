"""Evaluate a price for a quantity (SPEC.md section 4)."""

from decimal import ROUND_CEILING, Decimal

from .errors import PricingError
from .money import round_money, to_decimal

ZERO = Decimal(0)


def _flat(price, quantity):
    return price.unit_amount * quantity


def _graduated(tiers, quantity):
    total = ZERO
    lower = 0
    for tier in tiers:
        if quantity <= lower:
            break
        upper = quantity if tier.up_to is None else min(quantity, tier.up_to)
        total += (upper - lower) * tier.unit_amount + tier.flat_amount
        if tier.up_to is None:
            break
        lower = tier.up_to
    return total


def _volume(tiers, quantity):
    if quantity == 0:
        return ZERO
    for tier in tiers:
        if tier.up_to is None or quantity <= tier.up_to:
            return quantity * tier.unit_amount + tier.flat_amount
    raise PricingError("no tier covers the quantity")


def _package(price, quantity):
    if quantity == 0:
        return ZERO
    packages = (quantity / price.package_size).to_integral_value(rounding=ROUND_CEILING)
    return packages * price.package_amount


def unrounded_amount(price, quantity):
    quantity = to_decimal(quantity)
    if quantity < 0:
        raise PricingError(f"negative quantity {quantity} for price {price.id!r}")
    if price.scheme == "flat":
        return _flat(price, quantity)
    if price.scheme == "graduated":
        return _graduated(price.tiers, quantity)
    if price.scheme == "volume":
        return _volume(price.tiers, quantity)
    if price.scheme == "package":
        return _package(price, quantity)
    raise PricingError(f"unknown scheme {price.scheme!r}")


def price_amount(price, quantity):
    """Amount for ``quantity`` units, rounded to the price's currency."""
    return round_money(unrounded_amount(price, quantity), price.currency)


def describe_tiers(price):
    """One line per tier, used on invoice detail pages."""
    lines = []
    lower = 0
    for tier in price.tiers:
        upper = "∞" if tier.up_to is None else str(tier.up_to)
        text = f"{lower + 1}-{upper}: {tier.unit_amount}/unit"
        if tier.flat_amount:
            text += f" + {tier.flat_amount}"
        lines.append(text)
        if tier.up_to is not None:
            lower = tier.up_to
    return lines
