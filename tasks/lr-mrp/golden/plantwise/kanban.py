"""Kanban loop sizing for repetitive items."""

from decimal import ROUND_CEILING, Decimal

from .errors import PlanError

WORKING_DAYS_PER_YEAR = 250


def daily_demand(item, working_days=WORKING_DAYS_PER_YEAR):
    if working_days <= 0:
        raise PlanError("kanban: working days per year must be positive")
    return Decimal(item.annual_demand) / working_days


def card_count(item, container_qty, safety_factor="0.1", review_days=0, working_days=WORKING_DAYS_PER_YEAR):
    """Cards needed so the loop covers demand over the lead time plus review period, with a safety margin.

    ``ceil(daily demand * (lead time + review days) * (1 + safety factor) / container quantity)``,
    and never fewer than two cards.
    """
    if container_qty <= 0:
        raise PlanError(f"kanban {item.id}: container quantity must be positive")
    safety = Decimal(str(safety_factor))
    if safety < 0:
        raise PlanError(f"kanban {item.id}: safety factor must not be negative")
    days = item.lead_time + review_days
    cards = daily_demand(item, working_days) * days * (1 + safety) / container_qty
    return max(2, int(cards.to_integral_value(rounding=ROUND_CEILING)))


def loop_stock(item, container_qty, **kw):
    """Most stock the loop can hold: cards times container quantity."""
    return card_count(item, container_qty, **kw) * container_qty
