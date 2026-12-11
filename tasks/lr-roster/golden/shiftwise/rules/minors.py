from ..ages import is_minor
from ..breaks import paid_minutes
from ..clock import night_overlap_minutes
from ..weeks import week_key
from .base import Rule
from .hours import week_paid_minutes

MINOR_MAX_SHIFT_MINUTES = 8 * 60
MINOR_MAX_WEEK_MINUTES = 40 * 60


class MinorLimits(Rule):
    id = "minor"

    def check(self, emp, shift, others, calendar):
        if not is_minor(emp.birth_date, shift.date):
            return None
        start, end = shift.window()
        if night_overlap_minutes(start, end) > 0:
            return f"{emp.id} is under 18 and {shift.id} runs into 22:00-06:00"
        if paid_minutes(shift) > MINOR_MAX_SHIFT_MINUTES:
            return f"{emp.id} is under 18 and {shift.id} is over 8 paid hours"
        if week_paid_minutes(others, week_key(shift.date)) + paid_minutes(shift) > MINOR_MAX_WEEK_MINUTES:
            return f"{emp.id} is under 18 and would pass 40 h that week"
        return None
