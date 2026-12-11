"""Accounts-receivable aging (SPEC.md section 12)."""

from decimal import Decimal

from .formatting import format_plain

BUCKETS = ("current", "1-30", "31-60", "61-90", "90+")
ZERO = Decimal(0)


def bucket_for(days_past_due):
    if days_past_due <= 0:
        return "current"
    if days_past_due <= 30:
        return "1-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


def aging_report(invoices, as_of):
    """{currency: {bucket: amount}} of what is still owed on ``as_of``."""
    report = {}
    for inv in invoices:
        if inv.status != "open" or inv.date > as_of:
            continue
        remaining = inv.amount_remaining
        if remaining <= 0:
            continue
        buckets = report.setdefault(inv.currency, {b: ZERO for b in BUCKETS})
        buckets[bucket_for((as_of - inv.due_date).days)] += remaining
    return report


def format_aging(report):
    lines = []
    for currency in sorted(report):
        cells = " ".join(f"{b}={format_plain(report[currency][b], currency)}" for b in BUCKETS)
        lines.append(f"{currency} {cells}")
    return "; ".join(lines)
