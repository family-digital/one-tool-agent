"""The planning horizon: weekly buckets (SPEC.md section 2)."""

from datetime import timedelta

from .dates import iso_week_label, parse_date
from .errors import PlanError


class Horizon:
    """``weeks`` buckets of seven days, the first starting on ``start`` (a Monday)."""

    def __init__(self, start, weeks, calendar):
        self.start = parse_date(start, "horizon start")
        if self.start.weekday() != 0:
            raise PlanError(f"horizon start {self.start.isoformat()} is not a Monday")
        if not isinstance(weeks, int) or weeks < 1:
            raise PlanError(f"horizon weeks must be a positive whole number, got {weeks!r}")
        self.weeks = weeks
        self.calendar = calendar

    @property
    def end(self):
        """The first day after the horizon."""
        return self.start_of(self.weeks)

    def start_of(self, t):
        return self.start + timedelta(weeks=t)

    def last_day_of(self, t):
        return self.start_of(t) + timedelta(days=6)

    def bucket_of(self, d):
        """Index of the bucket holding ``d``: 0 for dates before the start, None after the end."""
        if d < self.start:
            return 0
        t = (d - self.start).days // 7
        return t if t < self.weeks else None

    def due_date(self, t):
        """The date a receipt planned in bucket ``t`` is due: the bucket's first working day."""
        return self.calendar.next_working(self.start_of(t))

    def label(self, t):
        return iso_week_label(self.start_of(t))

    def labels(self):
        return [self.label(t) for t in range(self.weeks)]

    def working_days(self, t):
        return self.calendar.working_days_between(self.start_of(t), self.last_day_of(t))
