"""Build a :class:`Dataset` from plain dictionaries (SPEC.md section 2)."""

from decimal import Decimal, InvalidOperation

from .clock import parse_date, parse_hhmm
from .errors import DataError
from .holidays import WEEKDAY_NAMES, HolidayCalendar, rule_from_dict
from .models import CONTRACT_MAX_HOURS, Dataset, Employee, Shift


def _decimal(value, where):
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise DataError(f"{where}: not a number: {value!r}") from None


def parse_range(text, where, allow_2400=True):
    try:
        a, b = str(text).split("-")
    except ValueError:
        raise DataError(f"{where}: expected 'HH:MM-HH:MM', got {text!r}") from None
    return parse_hhmm(a, allow_2400=False), parse_hhmm(b, allow_2400=allow_2400)


def parse_availability(raw, where):
    out = {i: [] for i in range(7)}
    for day, ranges in raw.items():
        key = day.lower()[:3]
        if key not in WEEKDAY_NAMES:
            raise DataError(f"{where}: unknown weekday {day!r}")
        if isinstance(ranges, str):
            ranges = [ranges]
        for text in ranges:
            out[WEEKDAY_NAMES.index(key)].append(parse_range(text, where))
    return out


def employee_from_dict(raw):
    eid = raw.get("id")
    if not eid:
        raise DataError("employee without an id")
    where = f"employee {eid}"
    contract = raw.get("contract", "full")
    if contract not in CONTRACT_MAX_HOURS:
        raise DataError(f"{where}: unknown contract {contract!r}")
    avail_raw = raw.get("availability")
    availability = None if avail_raw is None else parse_availability(avail_raw, where)
    birth = raw.get("birth_date")
    return Employee(
        id=eid,
        name=raw.get("name", eid),
        roles=frozenset(raw.get("roles", ())),
        hourly_rate=_decimal(raw.get("rate", "0"), f"{where} rate"),
        contract=contract,
        max_hours_week=raw.get("max_hours_week"),
        seniority=int(raw.get("seniority", 0)),
        birth_date=parse_date(birth) if birth else None,
        availability=availability,
        leave=frozenset(parse_date(d) for d in raw.get("leave", ())),
        rates={role: _decimal(v, f"{where} rate for {role}") for role, v in raw.get("rates", {}).items()},
    )


def shift_from_dict(raw):
    sid = raw.get("id")
    if not sid:
        raise DataError("shift without an id")
    where = f"shift {sid}"
    start, end = parse_range(raw["time"], where, allow_2400=False)
    headcount = int(raw.get("headcount", 1))
    if headcount < 1:
        raise DataError(f"{where}: headcount must be at least 1")
    return Shift(
        id=sid,
        site=raw.get("site", "main"),
        role=raw["role"],
        date=parse_date(raw["date"]),
        start_min=start,
        end_min=end,
        headcount=headcount,
    )


def load_dataset(data):
    employees = {}
    for raw in data.get("employees", ()):
        emp = employee_from_dict(raw)
        if emp.id in employees:
            raise DataError(f"duplicate employee id {emp.id!r}")
        employees[emp.id] = emp
    shifts = {}
    for raw in data.get("shifts", ()):
        shift = shift_from_dict(raw)
        if shift.id in shifts:
            raise DataError(f"duplicate shift id {shift.id!r}")
        shifts[shift.id] = shift
    calendar = HolidayCalendar(rule_from_dict(r) for r in data.get("holidays", ()))
    return Dataset(employees, shifts, calendar)
