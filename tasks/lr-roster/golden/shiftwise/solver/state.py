"""Who works what while a roster is being built."""

from collections import defaultdict

from ..breaks import paid_minutes
from ..weeks import week_key


class AssignmentState:
    def __init__(self, dataset):
        self.dataset = dataset
        self.by_employee = defaultdict(list)
        self.by_shift = defaultdict(list)

    def assign(self, employee_id, shift):
        self.by_employee[employee_id].append(shift)
        self.by_shift[shift.id].append(employee_id)

    def unassign(self, employee_id, shift):
        self.by_employee[employee_id].remove(shift)
        self.by_shift[shift.id].remove(employee_id)

    def shifts_of(self, employee_id):
        return list(self.by_employee[employee_id])

    def week_minutes(self, employee_id, key):
        return sum(paid_minutes(s) for s in self.by_employee[employee_id] if week_key(s.date) == key)

    def on_shift(self, shift_id):
        return list(self.by_shift[shift_id])
