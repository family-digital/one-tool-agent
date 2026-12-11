from ..breaks import paid_minutes
from ..weeks import week_key, week_label
from .base import Rule


def week_paid_minutes(shifts, key):
    return sum(paid_minutes(s) for s in shifts if week_key(s.date) == key)


class WeeklyHours(Rule):
    id = "weekly_hours"

    def check(self, emp, shift, others, calendar):
        key = week_key(shift.date)
        total = week_paid_minutes(others, key) + paid_minutes(shift)
        if total > emp.max_hours_week * 60:
            return f"{emp.id} would work {total / 60:g} h in {week_label(key)} (max {emp.max_hours_week})"
        return None
