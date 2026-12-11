from .base import Rule


class OneShiftPerDay(Rule):
    id = "one_per_day"

    def check(self, emp, shift, others, calendar):
        for other in others:
            if other.date == shift.date:
                return f"{emp.id} already works {other.id} on {shift.date}"
        return None
