"""Calendar arithmetic used by billing schedules and due dates."""

import calendar
from datetime import date, datetime, time, timedelta

UNITS = ("day", "week", "month", "year")


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def add_months(d, months):
    """Shift ``d`` by whole months, clamping the day to the month's length."""
    y, m = divmod(d.month - 1 + months, 12)
    year = d.year + y
    month = m + 1
    return date(year, month, min(d.day, days_in_month(year, month)))


def add_interval(d, unit, count):
    if unit == "day":
        return d + timedelta(days=count)
    if unit == "week":
        return d + timedelta(weeks=count)
    if unit == "month":
        return add_months(d, count)
    if unit == "year":
        return add_months(d, 12 * count)
    raise ValueError(f"unknown interval unit {unit!r}")


def months_in_interval(unit, count):
    """Length of an interval in months, for MRR normalisation."""
    if unit == "month":
        return count
    if unit == "year":
        return 12 * count
    raise ValueError(f"interval {count} {unit} has no whole-month length")


def roll_to_business_day(d):
    """Saturdays and Sundays move forward to the following Monday."""
    wd = d.weekday()
    if wd >= 5:
        return d + timedelta(days=7 - wd)
    return d


def days_between(start, end):
    return (end - start).days


def month_key(d):
    return (d.year, d.month)


def next_month_start(d):
    return add_months(date(d.year, d.month, 1), 1)


def split_by_month(start, end):
    """[(year, month, days)] covering ``[start, end)`` in calendar order."""
    out = []
    cursor = start
    while cursor < end:
        boundary = min(next_month_start(cursor), end)
        out.append((cursor.year, cursor.month, (boundary - cursor).days))
        cursor = boundary
    return out


def at_midnight(d):
    return datetime.combine(d, time.min)


def parse_date(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    return date.fromisoformat(str(value))


def parse_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return at_midnight(value)
    text = str(value).replace("Z", "")
    if "T" not in text and " " not in text:
        return at_midnight(date.fromisoformat(text))
    return datetime.fromisoformat(text)
