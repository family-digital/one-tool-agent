"""The MRP run (SPEC.md sections 10 to 13)."""

from dataclasses import dataclass, field

from .demand import independent_demand
from .errors import PlanError
from .explode import explode_order
from .horizon import Horizon
from .inventory import StockPool, lots_of
from .lowlevel import low_level_codes, planning_order
from .netting import plan_item
from .receipts import receipts_by_bucket, receipts_of


@dataclass
class MrpResult:
    horizon: Horizon
    codes: dict
    records: dict = field(default_factory=dict)
    pegs: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)

    def record(self, item_id):
        try:
            return self.records[item_id]
        except KeyError:
            raise PlanError(f"no MRP record for item {item_id!r}") from None

    def planned_orders(self):
        out = []
        for item_id in planning_order(self.codes):
            out.extend(self.records[item_id].orders)
        return out


def run_mrp(ds, start, weeks, fence=0):
    """Plan every item of dataset ``ds`` over ``weeks`` buckets from ``start``."""
    horizon = Horizon(start, weeks, ds.calendar)
    codes = low_level_codes(ds.items, ds.bom)
    result = MrpResult(horizon, codes)
    dependent = {item_id: [0] * weeks for item_id in ds.items}
    for item_id in planning_order(codes):
        item = ds.items[item_id]
        independent = independent_demand(item_id, ds.forecasts, ds.orders, horizon, fence)
        gross = [a + b for a, b in zip(independent, dependent[item_id])]
        receipts = receipts_by_bucket(ds.receipts, item_id, horizon)
        rec = plan_item(item, horizon, gross, receipts, StockPool(lots_of(ds.lots, item_id)))
        result.records[item_id] = rec
        for order in rec.orders:
            for peg in explode_order(order, ds.bom, ds.items):
                dependent[peg.component][peg.bucket] += peg.qty
                result.pegs.append(peg)
    result.exceptions = find_exceptions(result, ds)
    return result


def find_exceptions(result, ds):
    """Action messages, in planning order (SPEC.md section 13)."""
    horizon = result.horizon
    out = []
    for item_id in planning_order(result.codes):
        rec = result.records[item_id]
        for order in rec.orders:
            if order.release < horizon.start:
                out.append(f"RELEASE-LATE {item_id} {order.qty} due {order.due.isoformat()}")
        first = rec.first_planned_bucket()
        for r in receipts_of(ds.receipts, item_id):
            if r.date < horizon.start:
                out.append(f"PAST-DUE {r.id} {item_id} {r.qty}")
                continue
            t = horizon.bucket_of(r.date)
            if t is not None and first is not None and first < t:
                out.append(f"EXPEDITE {r.id} {item_id} {horizon.label(t)}->{horizon.label(first)}")
    return out
