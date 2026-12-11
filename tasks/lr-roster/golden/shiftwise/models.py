"""Employees, shifts and rosters."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .clock import fmt_hhmm, minutes_between, window

CONTRACT_MAX_HOURS = {"full": 48, "part": 32, "casual": 24}


@dataclass
class Employee:
    id: str
    name: str
    roles: frozenset
    hourly_rate: Decimal
    contract: str = "full"
    max_hours_week: int | None = None
    seniority: int = 0
    birth_date: date | None = None
    availability: dict | None = None
    leave: frozenset = frozenset()
    rates: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.max_hours_week is None:
            self.max_hours_week = CONTRACT_MAX_HOURS[self.contract]

    def rate_for(self, role):
        return self.rates.get(role, self.hourly_rate)


@dataclass(frozen=True)
class Shift:
    id: str
    site: str
    role: str
    date: date
    start_min: int
    end_min: int
    headcount: int = 1

    def window(self):
        return window(self.date, self.start_min, self.end_min)

    @property
    def scheduled_minutes(self):
        start, end = self.window()
        return minutes_between(start, end)

    @property
    def label(self):
        return f"{self.date.isoformat()} {fmt_hhmm(self.start_min)}-{fmt_hhmm(self.end_min)}"

    def sort_key(self):
        return (self.date, self.start_min, self.site, self.id)


@dataclass
class Roster:
    assignments: dict = field(default_factory=dict)
    unfilled: dict = field(default_factory=dict)

    def employees_on(self, shift_id):
        return list(self.assignments.get(shift_id, ()))

    def shifts_of(self, employee_id):
        return [sid for sid, emps in self.assignments.items() if employee_id in emps]

    def add(self, shift_id, employee_id):
        self.assignments.setdefault(shift_id, [])
        if employee_id not in self.assignments[shift_id]:
            self.assignments[shift_id].append(employee_id)

    def remove(self, shift_id, employee_id):
        self.assignments[shift_id].remove(employee_id)

    def copy(self):
        return Roster({k: list(v) for k, v in self.assignments.items()}, dict(self.unfilled))


@dataclass
class Dataset:
    employees: dict
    shifts: dict
    calendar: object

    def employee(self, employee_id):
        return self.employees[employee_id]

    def shift(self, shift_id):
        return self.shifts[shift_id]

    def ordered_shifts(self):
        return sorted(self.shifts.values(), key=Shift.sort_key)
