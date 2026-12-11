"""Purchase requisitions from planned orders of bought items."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from .errors import PlanError
from .lowlevel import planning_order

CENT = Decimal("0.01")


@dataclass
class PriceList:
    supplier: str
    breaks: list

    def unit_price(self, qty):
        """Price of the largest break whose minimum quantity is at most ``qty``."""
        best = None
        for minimum, price in sorted(self.breaks):
            if minimum <= qty:
                best = price
        if best is None:
            raise PlanError(f"supplier {self.supplier}: no price for a quantity of {qty}")
        return Decimal(str(best))


@dataclass
class Requisition:
    item: str
    supplier: str
    release: object
    qty: int
    unit_price: Decimal
    value: Decimal


def requisitions(result, items, price_lists):
    """One requisition per planned order of a bought item, in planning order then release date."""
    out = []
    for item_id in planning_order(result.codes):
        item = items[item_id]
        if item.is_made:
            continue
        for order in result.records[item_id].orders:
            prices = price_lists.get(item_id)
            if prices is None:
                price, supplier = item.unit_cost, "-"
            else:
                price, supplier = prices.unit_price(order.qty), prices.supplier
            value = (price * order.qty).quantize(CENT, rounding=ROUND_HALF_UP)
            out.append(Requisition(item_id, supplier, order.release, order.qty, price, value))
    return out


def spend_by_supplier(reqs):
    """``{supplier: total value}`` sorted by supplier."""
    totals = {}
    for r in reqs:
        totals[r.supplier] = totals.get(r.supplier, Decimal(0)) + r.value
    return dict(sorted(totals.items()))


def requisition_lines(reqs):
    return [f"{r.release.isoformat()} {r.supplier} {r.item} {r.qty} @ {r.unit_price} = {r.value}" for r in reqs]
