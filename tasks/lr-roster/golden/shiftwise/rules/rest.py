from datetime import timedelta

from .base import Rule

MIN_REST = timedelta(hours=11)


def gap_between(a, b):
    """Rest between two shifts, or None when they overlap."""
    a0, a1 = a.window()
    b0, b1 = b.window()
    if a1 <= b0:
        return b0 - a1
    if b1 <= a0:
        return a0 - b1
    return None


class MinRest(Rule):
    id = "min_rest"

    def check(self, emp, shift, others, calendar):
        for other in sorted(others, key=lambda s: s.window()[0]):
            gap = gap_between(shift, other)
            if gap is None:
                return f"{shift.id} overlaps {other.id}"
            if gap < MIN_REST:
                hours = gap.total_seconds() / 3600
                return f"only {hours:g} h between {shift.id} and {other.id}"
        return None
