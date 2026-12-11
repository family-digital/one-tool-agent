"""The open-shift board: who could still take each unfilled slot."""

from .rules import DEFAULT_RULES, check_all
from .solver.ranking import rank
from .solver.state import AssignmentState


def state_of(dataset, roster):
    state = AssignmentState(dataset)
    for shift in dataset.ordered_shifts():
        for emp_id in roster.employees_on(shift.id):
            state.assign(emp_id, shift)
    return state


def open_board(dataset, roster, rules=DEFAULT_RULES, limit=3):
    """``{shift id: [employee ids]}`` for shifts with open slots, in shift order.

    Candidates are employees not already on the shift who break no rule by
    taking it, ranked as the solver ranks them; at most ``limit`` are listed.
    """
    state = state_of(dataset, roster)
    board = {}
    for shift in dataset.ordered_shifts():
        if len(roster.employees_on(shift.id)) >= shift.headcount:
            continue
        taken = set(roster.employees_on(shift.id))
        candidates = []
        for emp_id in sorted(dataset.employees):
            if emp_id in taken:
                continue
            emp = dataset.employees[emp_id]
            if not check_all(emp, shift, state.shifts_of(emp_id), dataset.calendar, rules):
                candidates.append(emp)
        board[shift.id] = [emp.id for emp in rank(state, candidates, shift)][:limit]
    return board


def board_lines(board):
    return [f"{sid}: {', '.join(ids) if ids else '(nobody)'}" for sid, ids in board.items()]
