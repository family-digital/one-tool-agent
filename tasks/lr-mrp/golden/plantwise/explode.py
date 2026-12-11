"""Dependent demand from parents' planned orders (SPEC.md section 12)."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from .units import convert


@dataclass
class Peg:
    component: str
    bucket: int
    parent: str
    qty: int


def per_parent_unit(line, component_unit):
    """Component quantity (in the component's unit) per parent unit, before scrap."""
    return convert(line.qty, line.unit or component_unit, component_unit)


def component_qty(line, parent_qty, component_unit):
    """Whole units of the component needed for ``parent_qty`` of the parent, scrap included (SPEC.md 5)."""
    exact = Decimal(parent_qty) * per_parent_unit(line, component_unit) * (100 + line.scrap_pct) / 100
    return int(exact.to_integral_value(rounding=ROUND_CEILING))


def explode_order(order, bom, items):
    """``[Peg]`` for one planned order of a parent, using the lines effective on its release date."""
    pegs = []
    for line in bom.lines_for(order.item, order.release):
        comp = items[line.component]
        qty = component_qty(line, order.qty, comp.unit)
        if qty > 0:
            pegs.append(Peg(line.component, order.release_bucket, order.item, qty))
    return pegs
