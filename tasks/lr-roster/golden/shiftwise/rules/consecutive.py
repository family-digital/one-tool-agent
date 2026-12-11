from datetime import timedelta

from .base import Rule

MAX_CONSECUTIVE_DAYS = 6
ONE_DAY = timedelta(days=1)


def run_length(days, d):
    """Length of the run of consecutive dates through ``d`` (``d`` counts)."""
    n = 1
    x = d - ONE_DAY
    while x in days:
        n += 1
        x -= ONE_DAY
    x = d + ONE_DAY
    while x in days:
        n += 1
        x += ONE_DAY
    return n


class MaxConsecutiveDays(Rule):
    id = "consecutive_days"

    def check(self, emp, shift, others, calendar):
        days = {other.date for other in others}
        run = run_length(days, shift.date)
        if run > MAX_CONSECUTIVE_DAYS:
            return f"{emp.id} would work {run} days in a row"
        return None
