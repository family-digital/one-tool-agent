"""Text exports: timesheets and roster grids."""

from .clock import fmt_hhmm
from .pay.payslip import payroll
from .validate import shifts_by_employee
from .weeks import week_label


def timesheet_lines(dataset, roster):
    lines = []
    for emp_id, shifts in sorted(shifts_by_employee(dataset, roster).items()):
        for s in shifts:
            lines.append(f"{emp_id},{s.id},{s.date.isoformat()},{fmt_hhmm(s.start_min)},{fmt_hhmm(s.end_min)},{s.role},{s.site}")
    return lines


def roster_grid(dataset, roster):
    """One line per shift: 'id date start-end role: emp, emp'."""
    out = []
    for s in dataset.ordered_shifts():
        who = ", ".join(roster.employees_on(s.id)) or "-"
        out.append(f"{s.id} {s.label} {s.role}: {who}")
    return out


def payroll_lines(dataset, roster, key):
    slips = payroll(dataset, roster, key)
    out = [f"week {week_label(key)}"]
    for emp_id, slip in slips.items():
        out.append(f"{emp_id}: {slip.total}")
    return out
