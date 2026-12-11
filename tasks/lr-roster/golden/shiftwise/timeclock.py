"""Clock-in records checked against the roster.

Punch times are rounded to the nearest quarter hour before anything else:
up to 7 minutes past a quarter rounds down, 8 or more rounds up.  An
employee is late when the rounded clock-in is after the shift's start by
more than the grace minutes, and leaves early when the rounded clock-out is
before the shift's end by more than the grace minutes; within the grace the
difference counts as zero.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .clock import minutes_between
from .errors import DataError

QUARTER = 15


@dataclass(frozen=True)
class Punch:
    employee_id: str
    shift_id: str
    clock_in: datetime
    clock_out: datetime


def round_punch(moment):
    """``moment`` rounded to the nearest quarter hour (8 minutes past rounds up)."""
    base = moment.replace(minute=0, second=0, microsecond=0)
    minutes = moment.minute + (1 if moment.second or moment.microsecond else 0)
    quarters = (minutes + 7) // QUARTER
    return base + timedelta(minutes=quarters * QUARTER)


def parse_punch(raw):
    """A ``Punch`` from ``{"employee", "shift", "in", "out"}`` with ISO date-times."""
    where = f"punch {raw.get('employee', '?')}/{raw.get('shift', '?')}"
    try:
        clock_in = datetime.fromisoformat(raw["in"])
        clock_out = datetime.fromisoformat(raw["out"])
    except KeyError as exc:
        raise DataError(f"{where}: missing {exc.args[0]!r}") from None
    except (TypeError, ValueError):
        raise DataError(f"{where}: bad date-time") from None
    if clock_out <= clock_in:
        raise DataError(f"{where}: clock-out must be after clock-in")
    return Punch(str(raw.get("employee")), str(raw.get("shift")), clock_in, clock_out)


@dataclass(frozen=True)
class PunchCheck:
    late: int
    early: int
    worked: int


def check_punch(dataset, punch, grace=5):
    shift = dataset.shift(punch.shift_id)
    start, end = shift.window()
    cin, cout = round_punch(punch.clock_in), round_punch(punch.clock_out)
    late = max(0, minutes_between(start, cin))
    early = max(0, minutes_between(cout, end))
    return PunchCheck(late if late > grace else 0, early if early > grace else 0, minutes_between(cin, cout))


def punch_exceptions(dataset, roster, punches, grace=5):
    """Sorted lines: lateness, early leaving, missing and unrostered punches."""
    out = []
    seen = set()
    for punch in punches:
        key = (punch.shift_id, punch.employee_id)
        seen.add(key)
        if punch.shift_id not in dataset.shifts or punch.employee_id not in roster.employees_on(punch.shift_id):
            out.append(f"{punch.employee_id} {punch.shift_id} unrostered punch")
            continue
        result = check_punch(dataset, punch, grace)
        if result.late:
            out.append(f"{punch.employee_id} {punch.shift_id} late {result.late}")
        if result.early:
            out.append(f"{punch.employee_id} {punch.shift_id} early {result.early}")
    for shift_id, emp_ids in roster.assignments.items():
        for emp_id in emp_ids:
            if (shift_id, emp_id) not in seen:
                out.append(f"{emp_id} {shift_id} missing punch")
    return sorted(out)


def worked_minutes(dataset, roster, punches):
    """``{employee: rounded minutes worked}`` over rostered punches, sorted by employee."""
    totals = {}
    for punch in punches:
        if punch.shift_id in dataset.shifts and punch.employee_id in roster.employees_on(punch.shift_id):
            worked = minutes_between(round_punch(punch.clock_in), round_punch(punch.clock_out))
            totals[punch.employee_id] = totals.get(punch.employee_id, 0) + worked
    return dict(sorted(totals.items()))
