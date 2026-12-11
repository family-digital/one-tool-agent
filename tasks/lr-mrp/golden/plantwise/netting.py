"""Netting one item bucket by bucket (SPEC.md section 10)."""

from .lotsizing import order_quantity
from .record import MrpRecord, PlannedOrder


def projected_shortfalls(pool, item, t, gross, receipts, horizon):
    """Shortfalls below safety stock from bucket ``t`` on, with no new orders.

    ``pool`` is the stock after bucket ``t``'s receipts and requirements; it
    is not changed.
    """
    sim = pool.copy()
    out = [item.safety_stock - sim.total()]
    for k in range(t + 1, horizon.weeks):
        sim.expire(horizon.start_of(k))
        sim.add(receipts[k])
        sim.take(gross[k])
        out.append(item.safety_stock - sim.total())
    return out


def plan_item(item, horizon, gross, receipts, pool):
    """The item's MRP record; ``pool`` is its stock at the start and is used up."""
    rec = MrpRecord(item.id, horizon.weeks)
    rec.gross = list(gross)
    rec.receipts = list(receipts)
    pool.take(item.allocated)
    rec.start_on_hand = pool.total()
    for t in range(horizon.weeks):
        rec.expired[t] = pool.expire(horizon.start_of(t))
        pool.add(rec.receipts[t])
        pool.take(rec.gross[t])
        available = pool.total()
        if available < item.safety_stock:
            need = item.safety_stock - available
            shortfalls = projected_shortfalls(pool, item, t, rec.gross, rec.receipts, horizon)
            qty = order_quantity(item, need, shortfalls)
            pool.add(qty)
            rec.planned[t] = qty
        rec.on_hand[t] = pool.total()
    for t, qty in enumerate(rec.planned):
        if qty <= 0:
            continue
        due = horizon.due_date(t)
        release = horizon.calendar.subtract_working_days(due, item.lead_time)
        rb = horizon.bucket_of(release)
        rec.releases[rb] += qty
        rec.orders.append(PlannedOrder(item.id, qty, t, due, release, rb))
    return rec
