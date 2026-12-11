"""Revenue recognition by calendar month (SPEC.md section 11)."""

from datetime import timedelta
from decimal import Decimal

from .dates import split_by_month
from .money import allocate

ZERO = Decimal(0)


def line_schedule(line, currency):
    """[((year, month), amount)] for one line."""
    if line.net == 0:
        return []
    if line.kind == "usage":
        last_day = line.period_end - timedelta(days=1)
        return [((last_day.year, last_day.month), line.net)]
    parts = split_by_month(line.period_start, line.period_end)
    shares = allocate(line.net, [days for _, _, days in parts], currency)
    return [((y, m), share) for (y, m, _), share in zip(parts, shares)]


def recognize(invoices, currency):
    """Recognised revenue per (year, month) for finalized invoices in ``currency``."""
    buckets = {}
    for inv in invoices:
        if inv.status in ("draft", "void") or inv.currency != currency:
            continue
        for line in inv.lines:
            for key, amount in line_schedule(line, currency):
                buckets[key] = buckets.get(key, ZERO) + amount
    return dict(sorted(buckets.items()))
