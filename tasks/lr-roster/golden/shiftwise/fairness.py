"""How evenly work is spread (SPEC.md section 10)."""

from decimal import ROUND_HALF_UP, Decimal

from .breaks import paid_minutes
from .validate import shifts_by_employee
from .weeks import is_weekend

FOUR_PLACES = Decimal("0.0001")


def paid_hours_by_employee(dataset, roster):
    """{employee id: paid hours as Decimal}, including employees with no shift."""
    out = {emp_id: Decimal(0) for emp_id in dataset.employees}
    for emp_id, shifts in shifts_by_employee(dataset, roster).items():
        out[emp_id] = Decimal(sum(paid_minutes(s) for s in shifts)) / Decimal(60)
    return out


def gini(values):
    """Gini coefficient: sum of |xi - xj| over all ordered pairs / (2 n sum x)."""
    values = [Decimal(v) for v in values]
    n = len(values)
    total = sum(values, Decimal(0))
    if n == 0 or total == 0:
        return Decimal(0)
    diffs = sum((abs(a - b) for a in values for b in values), Decimal(0))
    return (diffs / (2 * n * total)).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def weekend_shift_counts(dataset, roster):
    out = {emp_id: 0 for emp_id in dataset.employees}
    for emp_id, shifts in shifts_by_employee(dataset, roster).items():
        out[emp_id] = sum(1 for s in shifts if is_weekend(s.date))
    return out


def summary(dataset, roster):
    hours = paid_hours_by_employee(dataset, roster)
    values = list(hours.values())
    return {
        "gini": gini(values),
        "max_hours": max(values) if values else Decimal(0),
        "min_hours": min(values) if values else Decimal(0),
        "weekend": weekend_shift_counts(dataset, roster),
    }
