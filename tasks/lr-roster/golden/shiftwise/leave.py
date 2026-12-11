"""Leave requests and paid-leave balances.

Paid leave accrues at ``accrual_rate`` hours per paid hour worked.  A request
for a range of dates is approved when the employee has no shift on those dates
and, for paid leave, the balance covers ``hours_per_day`` for each weekday in
the range (weekends are free).
"""

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from .breaks import paid_minutes
from .errors import RosterError


@dataclass
class LeaveRequest:
    employee_id: str
    first: object
    last: object
    paid: bool = True
    status: str = "pending"
    reason: str = ""

    def dates(self):
        out = []
        day = self.first
        while day <= self.last:
            out.append(day)
            day += timedelta(days=1)
        return out


@dataclass
class LeaveBook:
    accrual_rate: Decimal = Decimal("0.0769")
    hours_per_day: Decimal = Decimal("7.5")
    balances: dict = field(default_factory=dict)
    requests: list = field(default_factory=list)

    def balance(self, employee_id):
        return self.balances.get(employee_id, Decimal(0))

    def accrue(self, employee_id, shifts):
        worked = Decimal(sum(paid_minutes(s) for s in shifts)) / Decimal(60)
        gained = (worked * self.accrual_rate).quantize(Decimal("0.01"))
        self.balances[employee_id] = self.balance(employee_id) + gained
        return gained

    def cost(self, request):
        if not request.paid:
            return Decimal(0)
        weekdays = sum(1 for d in request.dates() if d.weekday() < 5)
        return self.hours_per_day * weekdays

    def decide(self, request, dataset, roster):
        if request.last < request.first:
            raise RosterError("leave request ends before it starts")
        booked = {dataset.shift(sid).date for sid in roster.shifts_of(request.employee_id)}
        clash = sorted(d for d in request.dates() if d in booked)
        if clash:
            request.status = "refused"
            request.reason = f"already rostered on {clash[0].isoformat()}"
        elif self.cost(request) > self.balance(request.employee_id):
            request.status = "refused"
            request.reason = "not enough paid leave"
        else:
            request.status = "approved"
            self.balances[request.employee_id] = self.balance(request.employee_id) - self.cost(request)
            emp = dataset.employee(request.employee_id)
            emp.leave = frozenset(set(emp.leave) | set(request.dates()))
        self.requests.append(request)
        return request.status
