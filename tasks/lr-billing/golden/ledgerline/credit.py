"""Customer credit balances (SPEC.md section 9)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class CreditEntry:
    customer_id: str
    on: date | None
    amount: Decimal
    reason: str


class CreditBook:
    def __init__(self):
        self._balances = {}
        self.history = []

    def balance(self, customer_id):
        return self._balances.get(customer_id, ZERO)

    def add(self, customer_id, amount, reason, on=None):
        if amount < 0:
            raise ValueError("credit added must not be negative")
        self._balances[customer_id] = self.balance(customer_id) + amount
        self.history.append(CreditEntry(customer_id, on, amount, reason))

    def apply(self, customer_id, amount_due, reason, on=None):
        """Use credit against ``amount_due``; returns the amount used."""
        if amount_due <= 0:
            return ZERO
        used = min(self.balance(customer_id), amount_due)
        if used > 0:
            self._balances[customer_id] = self.balance(customer_id) - used
            self.history.append(CreditEntry(customer_id, on, -used, reason))
        return used
