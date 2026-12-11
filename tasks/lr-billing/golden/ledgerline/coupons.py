"""Coupons and when they apply (SPEC.md section 7)."""

from dataclasses import dataclass
from decimal import Decimal

from .errors import LedgerlineError
from .money import to_decimal

DURATIONS = ("once", "repeating", "forever")


@dataclass(frozen=True)
class Coupon:
    id: str
    percent_off: Decimal | None = None
    amount_off: Decimal | None = None
    currency: str | None = None
    duration: str = "once"
    duration_in_periods: int | None = None
    applies_to: frozenset = frozenset()

    def __post_init__(self):
        if (self.percent_off is None) == (self.amount_off is None):
            raise LedgerlineError(f"coupon {self.id!r} needs exactly one of percent_off and amount_off")
        if self.duration not in DURATIONS:
            raise LedgerlineError(f"coupon {self.id!r}: unknown duration {self.duration!r}")
        if self.duration == "repeating" and not self.duration_in_periods:
            raise LedgerlineError(f"coupon {self.id!r}: repeating coupons need duration_in_periods")
        if self.percent_off is not None and not (0 < self.percent_off <= 100):
            raise LedgerlineError(f"coupon {self.id!r}: percent_off must be in (0, 100]")
        if self.amount_off is not None and self.currency is None:
            raise LedgerlineError(f"coupon {self.id!r}: amount_off coupons need a currency")

    @property
    def kind(self):
        return "percent" if self.percent_off is not None else "amount"

    def active_for(self, redeemed_at, period_index):
        """Whether the coupon discounts the invoice of ``period_index``."""
        if period_index < redeemed_at:
            return False
        if self.duration == "once":
            return period_index == redeemed_at
        if self.duration == "repeating":
            return period_index < redeemed_at + self.duration_in_periods
        return True

    def eligible(self, line):
        if line.kind not in ("recurring", "usage"):
            return False
        return not self.applies_to or line.product_id in self.applies_to


class CouponBook:
    def __init__(self):
        self._coupons = {}

    def add(self, coupon):
        if coupon.id in self._coupons:
            raise LedgerlineError(f"duplicate coupon id {coupon.id!r}")
        self._coupons[coupon.id] = coupon
        return coupon

    def get(self, coupon_id):
        try:
            return self._coupons[coupon_id]
        except KeyError:
            raise LedgerlineError(f"unknown coupon {coupon_id!r}") from None

    def active(self, sub, period_index):
        """Coupons of ``sub`` that apply to ``period_index``, in redemption order."""
        out = []
        for redemption in sub.redemptions:
            coupon = self.get(redemption.coupon_id)
            if coupon.active_for(redemption.period_index, period_index):
                out.append(coupon)
        return out


def coupon_from_dict(raw):
    return Coupon(
        id=raw["id"],
        percent_off=None if raw.get("percent_off") is None else to_decimal(raw["percent_off"]),
        amount_off=None if raw.get("amount_off") is None else to_decimal(raw["amount_off"]),
        currency=raw.get("currency"),
        duration=raw.get("duration", "once"),
        duration_in_periods=raw.get("duration_in_periods"),
        applies_to=frozenset(raw.get("applies_to", ())),
    )
