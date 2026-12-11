"""Available to promise for an item's planned supply.

Discrete ATP, computed from an MRP record and the item's customer orders:

1. Supply in bucket ``t`` is its scheduled plus planned receipts; bucket 0
   also holds the start on hand.
2. Bucket 0 and every bucket with supply are supply buckets.
3. The ATP of a supply bucket is its supply minus the customer orders of that
   bucket and of the buckets up to the next supply bucket.  Other buckets have
   ATP 0.
4. Working back from the last supply bucket, a negative ATP is set to 0 and
   taken from the supply bucket before it; bucket 0 may stay negative.
"""

from .demand import bucket_totals


def supply_by_bucket(record):
    supply = [r + p for r, p in zip(record.receipts, record.planned)]
    supply[0] += record.start_on_hand
    return supply


def discrete_atp(record, orders, horizon):
    weeks = horizon.weeks
    booked = bucket_totals(orders, record.item, horizon, past_due=True)
    supply = supply_by_bucket(record)
    starts = [t for t in range(weeks) if t == 0 or supply[t] > 0]
    atp = [0] * weeks
    for i, s in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else weeks
        atp[s] = supply[s] - sum(booked[s:end])
    for i in range(len(starts) - 1, 0, -1):
        s = starts[i]
        if atp[s] < 0:
            atp[starts[i - 1]] += atp[s]
            atp[s] = 0
    return atp


def cumulative(atp):
    out = []
    running = 0
    for value in atp:
        running += value
        out.append(running)
    return out


def earliest_promise(atp, qty, from_bucket=0):
    """First bucket at or after ``from_bucket`` whose cumulative ATP covers ``qty``, or None."""
    cum = cumulative(atp)
    for t in range(from_bucket, len(atp)):
        if cum[t] >= qty:
            return t
    return None
