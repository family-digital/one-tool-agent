"""Shift swaps between two employees (SPEC.md section 8)."""

from .errors import RosterError
from .rules import check_all
from .validate import shifts_by_employee


def swap_problems(dataset, roster, shift_id, from_id, to_id):
    """Rule ids ``to_id`` would break by taking ``shift_id`` over from ``from_id``."""
    if from_id not in roster.employees_on(shift_id):
        raise RosterError(f"{from_id} does not work {shift_id}")
    if to_id in roster.employees_on(shift_id):
        return ["already_on_shift"]
    shift = dataset.shift(shift_id)
    others = shifts_by_employee(dataset, roster).get(to_id, [])
    emp = dataset.employee(to_id)
    return [rule_id for rule_id, _ in check_all(emp, shift, others, dataset.calendar)]


def swap(dataset, roster, shift_id, from_id, to_id):
    problems = swap_problems(dataset, roster, shift_id, from_id, to_id)
    if problems:
        raise RosterError(f"{to_id} cannot take {shift_id}: {', '.join(problems)}")
    new = roster.copy()
    new.remove(shift_id, from_id)
    new.add(shift_id, to_id)
    return new
