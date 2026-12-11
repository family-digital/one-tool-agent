"""Billing periods.

A schedule is defined by an anchor date and an interval.  Period ``k``
starts ``k`` intervals after the anchor and ends where period ``k + 1``
starts (the end date is exclusive).
"""

from dataclasses import dataclass
from datetime import date

from .dates import add_interval


@dataclass(frozen=True)
class Period:
    index: int
    start: date
    end: date

    @property
    def days(self):
        return (self.end - self.start).days

    def contains(self, d):
        return self.start <= d < self.end

    def __str__(self):
        return f"#{self.index} {self.start.isoformat()}..{self.end.isoformat()}"


class BillingSchedule:
    def __init__(self, anchor, unit="month", count=1):
        if count < 1:
            raise ValueError("interval count must be at least 1")
        self.anchor = anchor
        self.unit = unit
        self.count = count

    def period_start(self, index):
        if index < 0:
            raise ValueError("period index must not be negative")
        return add_interval(self.anchor, self.unit, self.count * index)

    def period(self, index):
        return Period(index, self.period_start(index), self.period_start(index + 1))

    def period_containing(self, d):
        if d < self.anchor:
            return None
        index = 0
        while True:
            p = self.period(index)
            if p.contains(d):
                return p
            index += 1

    def periods_until(self, until, first_index=0):
        """Periods with ``first_index <= index`` that start on or before ``until``."""
        index = first_index
        while True:
            p = self.period(index)
            if p.start > until:
                return
            yield p
            index += 1
