"""Date helpers."""

from datetime import date, timedelta

from .errors import PlanError


def parse_date(value, what):
    """A ``date`` from an ISO string (or a date); ``what`` names the field in errors."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise PlanError(f"{what}: expected an ISO date, got {value!r}")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise PlanError(f"{what}: bad date {value!r}") from None


def optional_date(value, what):
    return None if value in (None, "") else parse_date(value, what)


def monday_of(d):
    return d - timedelta(days=d.weekday())


def iso_week_label(d):
    iso = d.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def daterange(first, last):
    """Every date from ``first`` to ``last`` inclusive."""
    d = first
    while d <= last:
        yield d
        d += timedelta(days=1)
