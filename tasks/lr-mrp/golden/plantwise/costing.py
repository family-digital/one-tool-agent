"""Standard cost roll-up (SPEC.md section 14)."""

from decimal import ROUND_HALF_UP, Decimal

from .errors import PlanError
from .explode import per_parent_unit

PLACES = Decimal("0.0001")


def rolled_costs(items, bom, on):
    """``{item: cost per stock unit}`` using the bill lines effective on date ``on``.

    A bought item costs its ``unit_cost``.  A made item costs its material
    (each component's rolled cost times the quantity per parent unit in the
    component's unit, scrap included), plus labour (run labour per unit plus
    setup cost spread over the costing lot), plus overhead charged on labour.
    Each item's cost is rounded to four decimals before its parents use it.
    """
    memo = {}
    active = set()

    def cost(item_id):
        if item_id in memo:
            return memo[item_id]
        if item_id in active:
            raise PlanError(f"bill of material cycle through {item_id}")
        active.add(item_id)
        item = items[item_id]
        if not item.is_made:
            value = item.unit_cost
        else:
            material = Decimal(0)
            for line in bom.lines_for(item_id, on):
                comp = items[line.component]
                per = per_parent_unit(line, comp.unit) * (100 + line.scrap_pct) / 100
                material += cost(line.component) * per
            labour = item.run_labor + item.setup_cost / item.costing_lot
            overhead = labour * item.overhead_rate
            value = material + labour + overhead
        active.discard(item_id)
        memo[item_id] = value.quantize(PLACES, rounding=ROUND_HALF_UP)
        return memo[item_id]

    return {item_id: cost(item_id) for item_id in sorted(items)}


def cost_breakdown(items, bom, on, item_id):
    """``(material, labour, overhead)`` of one made item, each rounded to four decimals."""
    costs = rolled_costs(items, bom, on)
    item = items[item_id]
    material = Decimal(0)
    for line in bom.lines_for(item_id, on):
        comp = items[line.component]
        material += costs[line.component] * per_parent_unit(line, comp.unit) * (100 + line.scrap_pct) / 100
    labour = item.run_labor + item.setup_cost / item.costing_lot
    overhead = labour * item.overhead_rate
    return tuple(x.quantize(PLACES, rounding=ROUND_HALF_UP) for x in (material, labour, overhead))
