"""Simple statistical forecasts that feed the plan as forecast entries."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from .dates import parse_date
from .errors import PlanError


def _numbers(history, what):
    values = [Decimal(str(v)) for v in history]
    if not values:
        raise PlanError(f"{what}: no history")
    return values


def moving_average(history, n):
    """Mean of the last ``n`` values of ``history``."""
    values = _numbers(history, "moving average")
    if n < 1 or n > len(values):
        raise PlanError(f"moving average: n must be from 1 to {len(values)}, got {n}")
    return sum(values[-n:]) / n


def exponential_smoothing(history, alpha, initial=None):
    """Smoothed level after the whole history; the level starts at ``initial`` or the first value."""
    values = _numbers(history, "exponential smoothing")
    alpha = Decimal(str(alpha))
    if not 0 < alpha <= 1:
        raise PlanError(f"exponential smoothing: alpha must be in (0, 1], got {alpha}")
    level = values[0] if initial is None else Decimal(str(initial))
    for v in values if initial is not None else values[1:]:
        level = alpha * v + (1 - alpha) * level
    return level


def whole(value):
    return int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def forecast_entries(item_id, start, weeks, level, growth=0):
    """Weekly forecast dictionaries for a dataset: ``level`` in the first week, plus ``growth`` each week after."""
    first = parse_date(start, "forecast start")
    if first.weekday() != 0:
        raise PlanError(f"forecast start {first.isoformat()} is not a Monday")
    out = []
    for w in range(weeks):
        qty = whole(Decimal(str(level)) + Decimal(str(growth)) * w)
        if qty > 0:
            out.append({"item": item_id, "date": (first + timedelta(weeks=w)).isoformat(), "qty": qty})
    return out


def tracking_signal(actuals, forecasts):
    """Sum of errors divided by the mean absolute deviation, rounded to two decimals; 0 when there is no error."""
    if len(actuals) != len(forecasts) or not actuals:
        raise PlanError("tracking signal: actuals and forecasts must be non-empty and of equal length")
    errors = [Decimal(str(a)) - Decimal(str(f)) for a, f in zip(actuals, forecasts)]
    mad = sum(abs(e) for e in errors) / len(errors)
    if mad == 0:
        return Decimal("0.00")
    return (sum(errors) / mad).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
