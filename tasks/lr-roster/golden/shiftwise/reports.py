"""Plain-text weekly reports for site managers."""

from decimal import Decimal

from .breaks import paid_minutes
from .coverage import coverage_by_day
from .pay.payslip import payroll
from .validate import shifts_by_employee, understaffed, validate_roster
from .weeks import dates_of_week, week_key, week_label


def hours_table(dataset, roster, key):
    """[(employee id, shifts, paid hours)] for the week, busiest first."""
    rows = []
    for emp_id, shifts in shifts_by_employee(dataset, roster).items():
        mine = [s for s in shifts if week_key(s.date) == key]
        if mine:
            hours = Decimal(sum(paid_minutes(s) for s in mine)) / Decimal(60)
            rows.append((emp_id, len(mine), hours))
    rows.sort(key=lambda r: (-r[2], r[0]))
    return rows


def week_report(dataset, roster, key):
    days = set(dates_of_week(key))
    lines = [f"Week {week_label(key)}"]
    lines.append("Hours:")
    for emp_id, count, hours in hours_table(dataset, roster, key):
        lines.append(f"  {emp_id:<6} {count:>2} shifts {hours:>6.2f} h")
    lines.append("Coverage:")
    for (day, site), (required, filled) in coverage_by_day(dataset, roster).items():
        if day in days:
            flag = "" if filled >= required else "  SHORT"
            lines.append(f"  {day.isoformat()} {site:<6} {filled}/{required}{flag}")
    short = [(sid, n) for sid, n in understaffed(dataset, roster) if dataset.shift(sid).date in days]
    lines.append(f"Open slots: {sum(n for _, n in short)}")
    problems = [v for v in validate_roster(dataset, roster) if v.date in days]
    lines.append(f"Rule problems: {len(problems)}")
    for v in problems:
        lines.append(f"  {v.short()} - {v.detail}")
    slips = payroll(dataset, roster, key)
    lines.append(f"Payroll: {sum((s.total for s in slips.values()), Decimal(0))}")
    return "\n".join(lines)
