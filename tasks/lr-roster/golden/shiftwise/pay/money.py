"""Cents."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def cents(amount):
    return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def per_minute(rate, minutes):
    """``minutes`` of work at an hourly ``rate``, unrounded."""
    return Decimal(rate) * Decimal(minutes) / Decimal(60)
