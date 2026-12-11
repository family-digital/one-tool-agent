"""Check a finished roster against every rule (SPEC.md section 8)."""

from .rules import DEFAULT_RULES
from .rules.base import Violation


def shifts_by_employee(dataset, roster):
    out = {}
    for shift_id, emp_ids in roster.assignments.items():
        shift = dataset.shift(shift_id)
        for emp_id in emp_ids:
            out.setdefault(emp_id, []).append(shift)
    for shifts in out.values():
        shifts.sort(key=lambda s: s.sort_key())
    return out


def validate_roster(dataset, roster, rules=DEFAULT_RULES):
    """Every violation, each shift judged against the employee's earlier shifts.

    Rules that compare shifts (rest, consecutive days, weekly hours) only look
    back, so a problem between two shifts is reported once, on the later one.
    """
    found = []
    for emp_id, shifts in sorted(shifts_by_employee(dataset, roster).items()):
        emp = dataset.employee(emp_id)
        for i, shift in enumerate(shifts):
            earlier = shifts[:i]
            for rule in rules:
                detail = rule.check(emp, shift, earlier, dataset.calendar)
                if detail:
                    found.append(Violation(rule.id, emp_id, shift.id, shift.date, detail))
    return sorted(found, key=Violation.sort_key)


def understaffed(dataset, roster):
    out = []
    for shift in dataset.ordered_shifts():
        have = len(roster.employees_on(shift.id))
        if have < shift.headcount:
            out.append((shift.id, shift.headcount - have))
    return out
