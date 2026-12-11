"""Coverage by day and site."""

from collections import OrderedDict


def coverage_by_day(dataset, roster):
    """{(date, site): (required, filled)} in date then site order."""
    table = {}
    for shift in dataset.ordered_shifts():
        key = (shift.date, shift.site)
        required, filled = table.get(key, (0, 0))
        table[key] = (required + shift.headcount, filled + len(roster.employees_on(shift.id)))
    return OrderedDict(sorted(table.items()))


def coverage_ratio(dataset, roster):
    required = sum(s.headcount for s in dataset.shifts.values())
    filled = sum(min(len(roster.employees_on(s.id)), s.headcount) for s in dataset.shifts.values())
    return filled, required


def format_coverage(table):
    return "\n".join(f"{d.isoformat()} {site}: {filled}/{required}" for (d, site), (required, filled) in table.items())
