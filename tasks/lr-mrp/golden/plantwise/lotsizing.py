"""Order quantities (SPEC.md section 11)."""

from decimal import ROUND_CEILING, Decimal

from .errors import PlanError


def ceil_div(a, b):
    return -(-a // b)


def eoq(item):
    """Economic order quantity in whole units; 0 when an input is missing (SPEC.md 11)."""
    if item.annual_demand <= 0 or item.order_cost <= 0 or item.unit_cost <= 0 or item.holding_rate <= 0:
        return 0
    value = (2 * Decimal(item.annual_demand) * item.order_cost / (item.unit_cost * item.holding_rate)).sqrt()
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def base_quantity(item, need, shortfalls):
    """The lot rule's quantity for a net requirement ``need`` (> 0).

    ``shortfalls[k]`` is how far the projected stock would be below safety
    stock ``k`` buckets from now if no further order were placed
    (``shortfalls[0] == need``).
    """
    rule = item.lot_rule
    if rule == "L4L":
        return need
    if rule == "FOQ":
        if item.foq <= 0:
            raise PlanError(f"item {item.id}: FOQ needs a positive foq")
        return item.foq * ceil_div(need, item.foq)
    if rule == "EOQ":
        return max(need, eoq(item))
    if rule == "POQ":
        window = shortfalls[: item.poq_periods]
        return max([need] + window)
    raise PlanError(f"item {item.id}: unknown lot rule {rule!r}")


def apply_modifiers(item, qty):
    """The item's minimum and multiple applied to ``qty`` (SPEC.md 11)."""
    if qty <= 0:
        return 0
    qty = max(qty, item.min_qty)
    if item.multiple > 1:
        qty = ceil_div(qty, item.multiple) * item.multiple
    return qty


def order_quantity(item, need, shortfalls=None):
    shortfalls = [need] if shortfalls is None else shortfalls
    return apply_modifiers(item, base_quantity(item, need, shortfalls))
