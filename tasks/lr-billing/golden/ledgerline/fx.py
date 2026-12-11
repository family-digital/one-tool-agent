"""Exchange rates.

A rate ``(BASE, QUOTE) -> r`` means one unit of BASE buys ``r`` units of
QUOTE.  See SPEC.md section 2 for the lookup order.
"""

from .errors import FxError
from .money import round_money, to_decimal

PIVOT = "USD"


class RateTable:
    def __init__(self, rates=None):
        self._rates = {}
        for (base, quote), rate in (rates or {}).items():
            self.set_rate(base, quote, rate)

    def set_rate(self, base, quote, rate):
        rate = to_decimal(rate)
        if rate <= 0:
            raise FxError(f"rate for {base}/{quote} must be positive")
        self._rates[(base.upper(), quote.upper())] = rate

    def _direct(self, base, quote, amount):
        """Convert unrounded through a direct or inverse rate, else None."""
        if (base, quote) in self._rates:
            return amount * self._rates[(base, quote)]
        if (quote, base) in self._rates:
            return amount / self._rates[(quote, base)]
        return None

    def convert_unrounded(self, amount, base, quote):
        base, quote = base.upper(), quote.upper()
        amount = to_decimal(amount)
        if base == quote:
            return amount
        value = self._direct(base, quote, amount)
        if value is not None:
            return value
        if PIVOT not in (base, quote):
            via = self._direct(base, PIVOT, amount)
            if via is not None:
                value = self._direct(PIVOT, quote, via)
                if value is not None:
                    return value
        raise FxError(f"no exchange rate from {base} to {quote}")

    def convert(self, amount, base, quote):
        """Convert and round once, to the quote currency's minor unit."""
        return round_money(self.convert_unrounded(amount, base, quote), quote)
