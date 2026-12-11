"""Turn hourly demand forecasts into headcounts for planned shifts.

A forecast gives, per site and date, the expected customers in each hour.
Each role has a service ratio (customers one person can serve per hour).
The headcount a shift should have is the largest hourly need over the hours
it covers, never below the minimum given for the role.
"""

import math
from dataclasses import dataclass

from .clock import split_by_day


@dataclass(frozen=True)
class RoleRatio:
    role: str
    customers_per_hour: int
    minimum: int = 1


def hourly_need(customers, ratio):
    if customers <= 0:
        return ratio.minimum
    return max(ratio.minimum, math.ceil(customers / ratio.customers_per_hour))


def hours_covered(shift):
    """[(date, hour)] for every clock hour the shift touches."""
    start, end = shift.window()
    out = []
    for day, seg0, seg1 in split_by_day(start, end):
        hour = seg0.hour
        if seg1.date() != seg0.date():
            last = 24
        elif seg1.minute == 0:
            last = seg1.hour
        else:
            last = seg1.hour + 1
        while hour < last:
            out.append((day, hour))
            hour += 1
    return out


def suggested_headcount(shift, forecast, ratios):
    """``forecast`` maps (site, date) to a list of 24 hourly customer counts."""
    ratio = ratios.get(shift.role)
    if ratio is None:
        return shift.headcount
    need = ratio.minimum
    for day, hour in hours_covered(shift):
        counts = forecast.get((shift.site, day))
        if counts is None:
            continue
        need = max(need, hourly_need(counts[hour], ratio))
    return need


def plan(shifts, forecast, ratios):
    """{shift id: suggested headcount} for shifts whose need differs from their headcount."""
    out = {}
    for shift in sorted(shifts, key=lambda s: s.sort_key()):
        need = suggested_headcount(shift, forecast, ratios)
        if need != shift.headcount:
            out[shift.id] = need
    return out
