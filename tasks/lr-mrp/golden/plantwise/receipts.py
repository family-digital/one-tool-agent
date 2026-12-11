"""Scheduled receipts: open purchase and work orders (SPEC.md section 9)."""

from dataclasses import dataclass


@dataclass
class ScheduledReceipt:
    id: str
    item: str
    date: object
    qty: int


def receipts_by_bucket(receipts, item_id, horizon):
    """Quantity per bucket; receipts dated before the horizon count in the first bucket."""
    totals = [0] * horizon.weeks
    for r in receipts:
        if r.item != item_id:
            continue
        t = horizon.bucket_of(r.date)
        if t is not None:
            totals[t] += r.qty
    return totals


def receipts_of(receipts, item_id):
    return sorted((r for r in receipts if r.item == item_id), key=lambda r: (r.date, r.id))
