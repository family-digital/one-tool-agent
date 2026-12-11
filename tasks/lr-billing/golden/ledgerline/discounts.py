"""Spread coupon discounts over invoice lines (SPEC.md section 7)."""

from decimal import Decimal

from .errors import LedgerlineError
from .invoice import AppliedDiscount
from .money import allocate, round_money

ZERO = Decimal(0)


def ordered_coupons(coupons):
    """Percent coupons first, then amount coupons, each group in redemption order."""
    return [c for c in coupons if c.kind == "percent"] + [c for c in coupons if c.kind == "amount"]


def coupon_amount(coupon, remaining, currency):
    if coupon.kind == "percent":
        return round_money(remaining * coupon.percent_off / 100, currency)
    if coupon.currency.upper() != currency:
        raise LedgerlineError(f"coupon {coupon.id!r} is in {coupon.currency}, invoice in {currency}")
    return min(round_money(coupon.amount_off, currency), remaining)


def apply_discounts(lines, coupons, currency):
    """Set ``line.discount`` on eligible lines; returns the applied discounts."""
    applied = []
    for coupon in ordered_coupons(coupons):
        indexes = [i for i, line in enumerate(lines) if coupon.eligible(line)]
        weights = [lines[i].amount - lines[i].discount for i in indexes]
        remaining = sum(weights, ZERO)
        if remaining <= 0:
            continue
        amount = coupon_amount(coupon, remaining, currency)
        for i, share in zip(indexes, allocate(amount, weights, currency)):
            lines[i].discount += share
        applied.append(AppliedDiscount(coupon.id, amount))
    return applied
