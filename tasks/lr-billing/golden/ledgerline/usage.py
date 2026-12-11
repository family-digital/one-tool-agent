"""Metered usage records and their aggregation (SPEC.md section 5)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .dates import at_midnight, parse_datetime
from .money import to_decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class UsageRecord:
    item_id: str
    quantity: Decimal
    timestamp: datetime
    key: str | None = None


def _in_window(ts, start, end):
    return start <= ts < end


class UsageLog:
    def __init__(self):
        self._records = []
        self._by_key = {}

    def __len__(self):
        return len(self._records)

    def record(self, item_id, quantity, timestamp, key=None):
        """Store a record; returns False when the idempotency key was seen."""
        rec = UsageRecord(item_id, to_decimal(quantity), parse_datetime(timestamp), key)
        if rec.quantity < 0:
            raise ValueError("usage quantity must not be negative")
        if key is not None:
            if key in self._by_key:
                return False
            self._by_key[key] = len(self._records)
        self._records.append(rec)
        return True

    def records_for(self, item_id, start, end):
        """Records of one item with ``start <= timestamp < end`` (dates)."""
        lo, hi = at_midnight(start), at_midnight(end)
        return [
            (seq, rec)
            for seq, rec in enumerate(self._records)
            if rec.item_id == item_id and _in_window(rec.timestamp, lo, hi)
        ]

    def aggregate(self, item_id, start, end, mode="sum"):
        found = self.records_for(item_id, start, end)
        if not found:
            return ZERO
        if mode == "sum":
            return sum((rec.quantity for _, rec in found), ZERO)
        if mode == "max":
            return max(rec.quantity for _, rec in found)
        if mode == "last":
            _, rec = max(found, key=lambda pair: (pair[1].timestamp, pair[0]))
            return rec.quantity
        raise ValueError(f"unknown aggregate {mode!r}")
