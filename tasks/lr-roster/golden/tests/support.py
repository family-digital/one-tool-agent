"""Small builders shared by the shiftwise tests."""

from datetime import date
from decimal import Decimal

from shiftwise.holidays import HolidayCalendar, rule_from_dict
from shiftwise.loader import load_dataset, shift_from_dict
from shiftwise.models import Employee

HOLIDAYS = [
    {"name": "New Year", "kind": "fixed", "month": 1, "day": 1},
    {"name": "Midsummer", "kind": "fixed", "month": 6, "day": 21},
    {"name": "Harvest", "kind": "weekday", "month": 9, "weekday": "mon", "n": 1},
]


def calendar():
    return HolidayCalendar(rule_from_dict(r) for r in HOLIDAYS)


def emp(eid="e1", roles=("cashier",), rate="20.00", seniority=0, **kw):
    return Employee(eid, eid.upper(), frozenset(roles), Decimal(rate), seniority=seniority, **kw)


def shift(sid="s1", day="2025-06-10", time="09:00-17:00", role="cashier", site="north", headcount=1):
    return shift_from_dict({"id": sid, "date": day, "time": time, "role": role, "site": site, "headcount": headcount})


def dataset(employees, shifts, holidays=HOLIDAYS):
    return load_dataset({"employees": employees, "shifts": shifts, "holidays": holidays})


def d(text):
    return date.fromisoformat(text)
