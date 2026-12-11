"""Decimal money helpers.

Every amount that leaves this module is rounded to the minor unit of its
currency with ROUND_HALF_UP.  Intermediate products (rates, proration
factors, tier prices) are kept unrounded until a helper here rounds them.
"""

from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from .currency import exponent, quantum
from .errors import CurrencyMismatch, LedgerlineError

ZERO = Decimal(0)


def to_decimal(value):
    """Convert ints, strings and floats (through ``str``) to Decimal."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise LedgerlineError("booleans are not amounts")
    if isinstance(value, float):
        return Decimal(str(value))
    try:
        return Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise LedgerlineError(f"not a decimal amount: {value!r}") from None


def round_money(amount, currency):
    """Round an amount to the currency's minor unit, halves away from zero."""
    return to_decimal(amount).quantize(quantum(currency), rounding=ROUND_HALF_UP)


def to_minor(amount, currency):
    """Integer count of minor units (cents, yen, fils) in a rounded amount."""
    return int(round_money(amount, currency).scaleb(exponent(currency)))


def from_minor(units, currency):
    return Decimal(units).scaleb(-exponent(currency)).quantize(quantum(currency))


def allocate(total, weights, currency):
    """Split ``total`` over ``weights`` so that the shares add up exactly.

    Each share is first floored to a whole minor unit; the minor units left
    over are handed out one at a time, largest fractional remainder first.
    Equal remainders go to the earlier weight.  Negative totals are split
    by magnitude and the sign restored on every share.
    """
    weights = [to_decimal(w) for w in weights]
    if any(w < 0 for w in weights):
        raise LedgerlineError("allocation weights must not be negative")
    wsum = sum(weights, ZERO)
    if wsum == 0:
        raise LedgerlineError("cannot allocate over zero weights")
    units = to_minor(total, currency)
    sign = -1 if units < 0 else 1
    units = abs(units)
    raw = [Decimal(units) * w / wsum for w in weights]
    shares = [int(r.to_integral_value(rounding=ROUND_FLOOR)) for r in raw]
    leftover = units - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: (shares[i] - raw[i], i))
    for i in order[:leftover]:
        shares[i] += 1
    return [from_minor(sign * s, currency) for s in shares]


class Money:
    """An immutable rounded amount in one currency."""

    __slots__ = ("amount", "currency")

    def __init__(self, amount, currency):
        currency = currency.upper()
        object.__setattr__(self, "currency", currency)
        object.__setattr__(self, "amount", round_money(amount, currency))

    def __setattr__(self, name, value):
        raise AttributeError("Money is immutable")

    @classmethod
    def zero(cls, currency):
        return cls(ZERO, currency)

    def _check(self, other):
        if not isinstance(other, Money):
            raise TypeError(f"expected Money, got {type(other).__name__}")
        if other.currency != self.currency:
            raise CurrencyMismatch(f"{self.currency} vs {other.currency}")

    def __add__(self, other):
        self._check(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other):
        self._check(other)
        return Money(self.amount - other.amount, self.currency)

    def __neg__(self):
        return Money(-self.amount, self.currency)

    def __mul__(self, factor):
        return Money(self.amount * to_decimal(factor), self.currency)

    __rmul__ = __mul__

    def __eq__(self, other):
        if not isinstance(other, Money):
            return NotImplemented
        return self.currency == other.currency and self.amount == other.amount

    def __lt__(self, other):
        self._check(other)
        return self.amount < other.amount

    def __le__(self, other):
        self._check(other)
        return self.amount <= other.amount

    def __hash__(self):
        return hash((self.amount, self.currency))

    def is_zero(self):
        return self.amount == 0

    def __repr__(self):
        return f"Money({str(self.amount)!r}, {self.currency!r})"
