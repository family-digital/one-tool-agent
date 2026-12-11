"""Pay weeks.  A pay week is an ISO week: Monday to Sunday."""

from datetime import date, timedelta


def week_start(d):
    return d - timedelta(days=d.weekday())


def week_key(d):
    """(ISO year, ISO week) of a date."""
    iso = d.isocalendar()
    return (iso.year, iso.week)


def week_label(key):
    year, week = key
    return f"{year}-W{week:02d}"


def parse_week(label):
    year, _, week = label.partition("-W")
    return (int(year), int(week))


def dates_of_week(key):
    year, week = key
    monday = date.fromisocalendar(year, week, 1)
    return [monday + timedelta(days=i) for i in range(7)]


def is_weekend(d):
    return d.weekday() >= 5
