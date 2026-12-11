"""Night, Sunday and public-holiday premiums.

Each worked minute earns at most one premium: the largest that applies.
"""

from decimal import Decimal

from ..clock import minutes_between, night_overlap_minutes, split_by_day
from .money import per_minute

HOLIDAY_RATE = Decimal("1.00")
SUNDAY_RATE = Decimal("0.50")
NIGHT_RATE = Decimal("0.25")


def premium_minutes(shift, calendar):
    """{'holiday': m, 'sunday': m, 'night': m} over the shift's scheduled time."""
    holiday = sunday = night = 0
    start, end = shift.window()
    for day, seg0, seg1 in split_by_day(start, end):
        minutes = minutes_between(seg0, seg1)
        if calendar.is_holiday(day):
            holiday += minutes
        elif day.weekday() == 6:
            sunday += minutes
        else:
            night += night_overlap_minutes(seg0, seg1)
    return {"holiday": holiday, "sunday": sunday, "night": night}


def premium_amount(minutes, rate):
    return (
        per_minute(rate, minutes["holiday"]) * HOLIDAY_RATE
        + per_minute(rate, minutes["sunday"]) * SUNDAY_RATE
        + per_minute(rate, minutes["night"]) * NIGHT_RATE
    )
