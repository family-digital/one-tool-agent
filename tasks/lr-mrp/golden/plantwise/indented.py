"""Multi-level bill reports."""

from decimal import Decimal

from .errors import PlanError
from .explode import per_parent_unit


def _normal(value):
    text = format(value.normalize(), "f")
    return text


def explode_levels(bom, items, top, on, qty=1):
    """``[(depth, component, quantity)]`` depth first in line order, for ``qty`` units of ``top``.

    Quantities are exact (scrap included, not rounded) in each component's
    stock unit, using the lines that apply on ``on``.
    """
    if top not in items:
        raise PlanError(f"indented bill: unknown item {top!r}")
    out = []

    def walk(parent, parent_qty, depth, path):
        for line in bom.lines_for(parent, on):
            if line.component in path:
                raise PlanError(f"bill of material cycle through {line.component}")
            comp = items[line.component]
            q = parent_qty * per_parent_unit(line, comp.unit) * (100 + line.scrap_pct) / 100
            out.append((depth, line.component, q))
            walk(line.component, q, depth + 1, path | {line.component})

    walk(top, Decimal(qty), 1, {top})
    return out


def indented_bill(bom, items, top, on, qty=1):
    """Text lines: dots for depth, then component, quantity and unit."""
    return [f"{'.' * depth}{comp} {_normal(q)} {items[comp].unit}" for depth, comp, q in explode_levels(bom, items, top, on, qty)]


def summarized_bill(bom, items, top, on, qty=1):
    """``{component: total exact quantity}`` over all levels, sorted by component."""
    totals = {}
    for _, comp, q in explode_levels(bom, items, top, on, qty):
        totals[comp] = totals.get(comp, Decimal(0)) + q
    return dict(sorted(totals.items()))
