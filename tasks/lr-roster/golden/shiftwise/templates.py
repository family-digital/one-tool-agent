"""Weekly shift templates expanded into concrete shifts.

A template says, for each weekday, which shifts a site runs::

    {"site": "north", "weekdays": ["mon", "tue"], "time": "07:00-15:00",
     "role": "cashier", "headcount": 2, "prefix": "N"}

Expanding it over a date range gives one shift per matching date with the id
``{prefix}{MMDD}-{n}`` where ``n`` counts the template's shifts on that date.
"""

from datetime import timedelta

from .errors import DataError
from .holidays import WEEKDAY_NAMES
from .loader import shift_from_dict


def _weekdays(raw, where):
    names = raw.get("weekdays", WEEKDAY_NAMES)
    out = set()
    for name in names:
        key = str(name).lower()[:3]
        if key not in WEEKDAY_NAMES:
            raise DataError(f"{where}: unknown weekday {name!r}")
        out.add(WEEKDAY_NAMES.index(key))
    return out


def expand(templates, first, last, skip_holidays=None):
    """Shifts dicts for every date in ``[first, last]``.

    ``skip_holidays`` is an optional calendar; templates with
    ``"closed_on_holidays": true`` produce nothing on its holidays.
    """
    out = []
    counters = {}
    day = first
    while day <= last:
        for i, raw in enumerate(templates):
            where = f"template {i + 1}"
            if day.weekday() not in _weekdays(raw, where):
                continue
            if raw.get("closed_on_holidays") and skip_holidays is not None and skip_holidays.is_holiday(day):
                continue
            prefix = raw.get("prefix", raw.get("site", "S")[:1].upper())
            key = (prefix, day)
            counters[key] = counters.get(key, 0) + 1
            out.append({
                "id": f"{prefix}{day.strftime('%m%d')}-{counters[key]}",
                "date": day.isoformat(),
                "time": raw["time"],
                "role": raw["role"],
                "site": raw.get("site", "main"),
                "headcount": raw.get("headcount", 1),
            })
        day += timedelta(days=1)
    return out


def expand_shifts(templates, first, last, skip_holidays=None):
    """Like :func:`expand`, returning :class:`Shift` objects."""
    return [shift_from_dict(raw) for raw in expand(templates, first, last, skip_holidays)]
