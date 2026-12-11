"""Payslips for one pay week (SPEC.md section 9)."""

from dataclasses import dataclass, field
from decimal import Decimal

from ..breaks import paid_minutes, unpaid_break
from ..validate import shifts_by_employee
from ..weeks import week_key, week_label
from .money import cents, per_minute
from .overtime import OVERTIME_RATE, daily_overtime_minutes, weekly_overtime_minutes
from .premiums import premium_amount, premium_minutes

ZERO = Decimal(0)


@dataclass
class PayLine:
    shift_id: str
    role: str
    rate: Decimal
    scheduled: int
    paid: int
    premium_minutes: dict
    daily_ot_minutes: int
    base: Decimal
    premium: Decimal
    daily_ot: Decimal
    amount: Decimal


@dataclass
class Payslip:
    employee_id: str
    week: tuple
    lines: list = field(default_factory=list)
    weekly_ot_minutes: int = 0
    weekly_ot: Decimal = ZERO

    @property
    def paid_minutes(self):
        return sum(line.paid for line in self.lines)

    @property
    def total(self):
        return sum((line.amount for line in self.lines), ZERO) + self.weekly_ot

    def summary(self):
        return (
            f"{self.employee_id} {week_label(self.week)} shifts={len(self.lines)} "
            f"paid={self.paid_minutes / 60:.2f}h ot={self.weekly_ot_minutes}m total={self.total}"
        )


def pay_line(emp, shift, calendar):
    rate = emp.rate_for(shift.role)
    scheduled = shift.scheduled_minutes
    paid = scheduled - unpaid_break(scheduled)
    minutes = premium_minutes(shift, calendar)
    daily = daily_overtime_minutes(paid)
    base = per_minute(rate, paid)
    premium = premium_amount(minutes, rate)
    daily_pay = per_minute(rate, daily) * OVERTIME_RATE
    return PayLine(
        shift_id=shift.id,
        role=shift.role,
        rate=rate,
        scheduled=scheduled,
        paid=paid,
        premium_minutes=minutes,
        daily_ot_minutes=daily,
        base=base,
        premium=premium,
        daily_ot=daily_pay,
        amount=cents(base + premium + daily_pay),
    )


def payslip(emp, shifts, calendar, key):
    """Pay for the shifts of ``emp`` that start in pay week ``key``."""
    slip = Payslip(emp.id, key)
    for shift in sorted(shifts, key=lambda s: s.sort_key()):
        if week_key(shift.date) == key:
            slip.lines.append(pay_line(emp, shift, calendar))
    slip.weekly_ot_minutes = weekly_overtime_minutes(
        [line.paid for line in slip.lines], [line.daily_ot_minutes for line in slip.lines]
    )
    slip.weekly_ot = cents(per_minute(emp.hourly_rate, slip.weekly_ot_minutes) * OVERTIME_RATE)
    return slip


def payroll(dataset, roster, key):
    """{employee id: Payslip} for everyone with a shift in week ``key``."""
    out = {}
    for emp_id, shifts in sorted(shifts_by_employee(dataset, roster).items()):
        slip = payslip(dataset.employee(emp_id), shifts, dataset.calendar, key)
        if slip.lines:
            out[emp_id] = slip
    return out


def payroll_total(slips):
    return sum((slip.total for slip in slips.values()), ZERO)


def paid_minutes_of(shift):
    return paid_minutes(shift)
