"""Clock-time helpers.

Times of day are integers: minutes after midnight (0..1440).  A shift or an
availability window whose end is not after its start runs past midnight.
"""

from datetime import date, datetime, time, timedelta

from .errors import DataError

MINUTES_PER_DAY = 1440
NIGHT_START = 22 * 60
NIGHT_END = 6 * 60


def parse_hhmm(text, allow_2400=False):
    """'07:30' -> 450.  '24:00' is accepted only where a day may end."""
    try:
        hh, mm = str(text).strip().split(":")
        hours, minutes = int(hh), int(mm)
    except ValueError:
        raise DataError(f"not a time of day: {text!r}") from None
    if not 0 <= minutes < 60:
        raise DataError(f"minutes out of range in {text!r}")
    if hours == 24 and minutes == 0 and allow_2400:
        return MINUTES_PER_DAY
    if not 0 <= hours < 24:
        raise DataError(f"hours out of range in {text!r}")
    return hours * 60 + minutes


def fmt_hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def at(d, minutes):
    return datetime.combine(d, time()) + timedelta(minutes=minutes)


def window(d, start_min, end_min):
    """Concrete [start, end) datetimes of a time range that starts on ``d``."""
    start = at(d, start_min)
    if end_min > start_min:
        return start, at(d, end_min)
    return start, at(d + timedelta(days=1), end_min)


def minutes_between(a, b):
    return int((b - a).total_seconds() // 60)


def overlap_minutes(a0, a1, b0, b1):
    return max(0, minutes_between(max(a0, b0), min(a1, b1)))


def split_by_day(start, end):
    """[(calendar date, segment start, segment end)] of ``[start, end)``."""
    out = []
    cursor = start
    while cursor < end:
        midnight = datetime.combine(cursor.date() + timedelta(days=1), time())
        seg_end = min(midnight, end)
        out.append((cursor.date(), cursor, seg_end))
        cursor = seg_end
    return out


def night_overlap_minutes(start, end):
    """Minutes of ``[start, end)`` that fall between 22:00 and 06:00."""
    total = 0
    day = start.date() - timedelta(days=1)
    while at(day, NIGHT_START) < end:
        night0 = at(day, NIGHT_START)
        night1 = at(day + timedelta(days=1), NIGHT_END)
        total += overlap_minutes(start, end, night0, night1)
        day += timedelta(days=1)
    return total


def parse_date(value):
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise DataError(f"not an ISO date: {value!r}") from None
