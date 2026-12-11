"""Daily and weekly overtime."""

from decimal import Decimal

DAILY_LIMIT_MINUTES = 10 * 60
WEEKLY_LIMIT_MINUTES = 40 * 60
OVERTIME_RATE = Decimal("0.5")


def daily_overtime_minutes(paid_minutes):
    return max(0, paid_minutes - DAILY_LIMIT_MINUTES)


def weekly_overtime_minutes(paid, daily):
    """Paid minutes past 40 h in the week that are not already daily overtime."""
    return max(0, sum(paid) - WEEKLY_LIMIT_MINUTES - sum(daily))
