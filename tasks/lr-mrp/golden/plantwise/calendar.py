"""The plant's working calendar (SPEC.md section 2)."""

from datetime import timedelta

from .dates import daterange, parse_date
from .errors import PlanError

WEEKDAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class WorkCalendar:
    """Working days are the plant's working weekdays that are not holidays."""

    def __init__(self, holidays=(), workdays=("mon", "tue", "wed", "thu", "fri")):
        self.holidays = frozenset(parse_date(h, "calendar.holidays") for h in holidays)
        days = []
        for name in workdays:
            key = str(name).strip().lower()[:3]
            if key not in WEEKDAY_NAMES:
                raise PlanError(f"calendar.workdays: unknown weekday {name!r}")
            days.append(WEEKDAY_NAMES.index(key))
        if not days:
            raise PlanError("calendar.workdays: at least one working weekday is needed")
        self.workdays = frozenset(days)

    def is_working(self, d):
        return d.weekday() in self.workdays and d not in self.holidays

    def next_working(self, d):
        """``d`` itself when it is a working day, otherwise the next working day."""
        while not self.is_working(d):
            d += timedelta(days=1)
        return d

    def previous_working(self, d):
        """``d`` itself when it is a working day, otherwise the working day before."""
        while not self.is_working(d):
            d -= timedelta(days=1)
        return d

    def subtract_working_days(self, d, n):
        """The date ``n`` working days before ``d``; ``d`` itself is not counted."""
        if n < 0:
            raise PlanError(f"lead time must not be negative, got {n}")
        while n > 0:
            d -= timedelta(days=1)
            if self.is_working(d):
                n -= 1
        return d

    def add_working_days(self, d, n):
        """The date ``n`` working days after ``d``; ``d`` itself is not counted."""
        if n < 0:
            raise PlanError(f"cannot add {n} working days")
        while n > 0:
            d += timedelta(days=1)
            if self.is_working(d):
                n -= 1
        return d

    def working_days_between(self, first, last):
        """Working days from ``first`` to ``last``, both included."""
        return sum(1 for d in daterange(first, last) if self.is_working(d))
