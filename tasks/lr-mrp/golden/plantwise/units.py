"""Units of measure (SPEC.md section 3).

Each unit belongs to a dimension and has a size in that dimension's base
unit.  Quantities convert only within a dimension.
"""

from decimal import Decimal

from .errors import PlanError

UNITS = {
    "ea": ("count", Decimal(1)),
    "pair": ("count", Decimal(2)),
    "dozen": ("count", Decimal(12)),
    "box50": ("count", Decimal(50)),
    "g": ("mass", Decimal(1)),
    "kg": ("mass", Decimal(1000)),
    "ml": ("volume", Decimal(1)),
    "l": ("volume", Decimal(1000)),
    "mm": ("length", Decimal(1)),
    "m": ("length", Decimal(1000)),
}


def _pairs():
    table = {}
    for a, (dim_a, size_a) in UNITS.items():
        for b, (dim_b, size_b) in UNITS.items():
            if a != b and dim_a == dim_b:
                table[(a, b)] = size_a / size_b
    return table


PAIRS = _pairs()


def check_unit(unit, what):
    if unit not in UNITS:
        raise PlanError(f"{what}: unknown unit {unit!r}")
    return unit


def factor(from_unit, to_unit):
    """How many ``to_unit`` one ``from_unit`` is."""
    if from_unit == to_unit:
        return Decimal(1)
    try:
        return PAIRS[(from_unit, to_unit)]
    except KeyError:
        raise PlanError(f"cannot convert {from_unit} to {to_unit}") from None


def convert(qty, from_unit, to_unit):
    return Decimal(qty) * factor(from_unit, to_unit)


def dimension(unit):
    return UNITS[check_unit(unit, "unit")][0]
