"""Labour cost forecast per site and week, from a roster and the pay rules."""

from collections import defaultdict
from decimal import Decimal

from .pay.payslip import pay_line
from .validate import shifts_by_employee
from .weeks import week_key, week_label


def cost_by_site(dataset, roster):
    """{(site, week label): cost of shift amounts} (weekly overtime excluded)."""
    totals = defaultdict(lambda: Decimal(0))
    for emp_id, shifts in shifts_by_employee(dataset, roster).items():
        emp = dataset.employee(emp_id)
        for s in shifts:
            totals[(s.site, week_label(week_key(s.date)))] += pay_line(emp, s, dataset.calendar).amount
    return dict(sorted(totals.items()))


def over_budget(costs, budgets):
    """[(site, week, cost, budget)] where the cost passes the budget."""
    out = []
    for (site, week), cost in costs.items():
        budget = budgets.get((site, week))
        if budget is not None and cost > Decimal(budget):
            out.append((site, week, cost, Decimal(budget)))
    return out
