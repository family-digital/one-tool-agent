from ..availability import is_available, on_leave
from .base import Rule


class Availability(Rule):
    id = "availability"

    def check(self, emp, shift, others, calendar):
        if on_leave(emp, shift):
            return f"{emp.id} is on leave on {shift.date}"
        if not is_available(emp, shift):
            return f"{emp.id} is not available for {shift.label}"
        return None
