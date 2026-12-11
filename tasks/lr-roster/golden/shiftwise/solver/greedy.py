"""Fill shifts one slot at a time, in shift order (SPEC.md section 7)."""

from ..models import Roster
from ..rules import DEFAULT_RULES, check_all
from .ranking import rank
from .state import AssignmentState


def eligible(dataset, state, shift, rules=DEFAULT_RULES):
    out = []
    taken = set(state.on_shift(shift.id))
    for emp_id in sorted(dataset.employees):
        if emp_id in taken:
            continue
        emp = dataset.employees[emp_id]
        if not check_all(emp, shift, state.shifts_of(emp_id), dataset.calendar, rules):
            out.append(emp)
    return out


def solve(dataset, preassigned=None, rules=DEFAULT_RULES):
    """Build a roster.  ``preassigned`` maps shift id -> employee ids kept as given."""
    state = AssignmentState(dataset)
    roster = Roster()
    for shift_id, emp_ids in (preassigned or {}).items():
        shift = dataset.shift(shift_id)
        for emp_id in emp_ids:
            state.assign(emp_id, shift)
            roster.add(shift_id, emp_id)
    for shift in dataset.ordered_shifts():
        missing = shift.headcount - len(state.on_shift(shift.id))
        for _ in range(missing):
            candidates = rank(state, eligible(dataset, state, shift, rules), shift)
            if not candidates:
                roster.unfilled[shift.id] = roster.unfilled.get(shift.id, 0) + 1
                continue
            chosen = candidates[0]
            state.assign(chosen.id, shift)
            roster.add(shift.id, chosen.id)
    return roster
