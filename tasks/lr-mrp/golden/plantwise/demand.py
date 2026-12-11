"""Independent demand: forecasts and customer orders (SPEC.md section 8)."""

from dataclasses import dataclass


@dataclass
class Forecast:
    item: str
    date: object
    qty: int


@dataclass
class CustomerOrder:
    id: str
    item: str
    date: object
    qty: int


def bucket_totals(entries, item_id, horizon, past_due):
    totals = [0] * horizon.weeks
    for entry in entries:
        if entry.item != item_id:
            continue
        if entry.date < horizon.start and not past_due:
            continue
        t = horizon.bucket_of(entry.date)
        if t is not None:
            totals[t] += entry.qty
    return totals


def independent_demand(item_id, forecasts, orders, horizon, fence):
    """Gross independent requirements of one item per bucket (SPEC.md 8).

    ``fence`` is the demand time fence.  Orders dated before the horizon are
    past due and count in the first bucket; forecasts dated before the
    horizon are dropped.
    """
    fc = bucket_totals(forecasts, item_id, horizon, past_due=False)
    od = bucket_totals(orders, item_id, horizon, past_due=True)
    return [od[t] if t < fence else max(fc[t], od[t]) for t in range(horizon.weeks)]
