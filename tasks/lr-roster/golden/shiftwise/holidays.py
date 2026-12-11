"""Public holidays and their observed dates (SPEC.md section 3)."""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from .errors import DataError

WEEKDAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass(frozen=True)
class FixedHoliday:
    name: str
    month: int
    day: int
    observe: bool = True

    def actual(self, year):
        return date(year, self.month, self.day)


@dataclass(frozen=True)
class WeekdayHoliday:
    name: str
    month: int
    weekday: int
    n: int

    def actual(self, year):
        return nth_weekday(year, self.month, self.weekday, self.n)


def nth_weekday(year, month, weekday, n):
    """The ``n``-th ``weekday`` (0 = Monday) of a month; ``n = -1`` is the last."""
    if n == -1:
        last = date(year, month, calendar.monthrange(year, month)[1])
        offset = (last.weekday() - weekday) % 7
        return last - timedelta(days=offset)
    if not 1 <= n <= 5:
        raise DataError(f"week number {n} out of range")
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    found = first + timedelta(days=offset + 7 * (n - 1))
    if found.month != month:
        raise DataError(f"there is no week {n} weekday {weekday} in {year}-{month:02d}")
    return found


def observed(d):
    """Weekend holidays move to the nearest weekday: Saturday back, Sunday forward."""
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


class HolidayCalendar:
    def __init__(self, rules=()):
        self.rules = list(rules)
        self._cache = {}

    def dates(self, year):
        """{observed date: name} for one year."""
        if year not in self._cache:
            found = {}
            for rule in self.rules:
                day = rule.actual(year)
                if isinstance(rule, FixedHoliday) and rule.observe:
                    day = observed(day)
                found[day] = rule.name
            self._cache[year] = dict(sorted(found.items()))
        return self._cache[year]

    def is_holiday(self, d):
        return d in self.dates(d.year)

    def name(self, d):
        return self.dates(d.year).get(d)

    def between(self, start, end):
        """Observed holidays with ``start <= date <= end``."""
        out = []
        for year in range(start.year - 1, end.year + 2):
            out.extend(d for d in self.dates(year) if start <= d <= end)
        return sorted(out)


def rule_from_dict(raw):
    kind = raw.get("kind", "fixed")
    if kind == "fixed":
        return FixedHoliday(raw["name"], int(raw["month"]), int(raw["day"]), bool(raw.get("observe", True)))
    if kind == "weekday":
        weekday = raw["weekday"]
        if isinstance(weekday, str):
            weekday = WEEKDAY_NAMES.index(weekday.lower()[:3])
        return WeekdayHoliday(raw["name"], int(raw["month"]), int(weekday), int(raw["n"]))
    raise DataError(f"holiday {raw.get('name')!r}: unknown kind {kind!r}")
