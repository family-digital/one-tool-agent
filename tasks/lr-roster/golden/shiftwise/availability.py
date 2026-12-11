"""When an employee can work (SPEC.md section 4)."""

from datetime import timedelta

from .clock import window


def concrete_windows(emp, d):
    """Availability windows of ``d``'s weekday, as datetimes anchored on ``d``."""
    return [window(d, start, end) for start, end in emp.availability.get(d.weekday(), ())]


def covering_windows(emp, shift):
    """Windows that could contain a shift starting on ``shift.date``.

    A window of the previous day that runs past midnight can cover a shift
    that starts after midnight, so both days are looked at.
    """
    day = shift.date
    return concrete_windows(emp, day - timedelta(days=1)) + concrete_windows(emp, day)


def on_leave(emp, shift):
    return shift.date in emp.leave


def is_available(emp, shift):
    if on_leave(emp, shift):
        return False
    if emp.availability is None:
        return True
    start, end = shift.window()
    return any(w0 <= start and end <= w1 for w0, w1 in covering_windows(emp, shift))
