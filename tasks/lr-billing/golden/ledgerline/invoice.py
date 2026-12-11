"""Invoice and invoice line models with their derived totals (SPEC.md section 9)."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

ZERO = Decimal(0)
LINE_KINDS = ("recurring", "usage", "proration")


@dataclass
class InvoiceLine:
    kind: str
    description: str
    product_id: str
    item_id: str
    price_id: str
    quantity: Decimal
    amount: Decimal
    period_start: date
    period_end: date
    tax_behavior: str = "exclusive"
    discount: Decimal = ZERO
    taxes: list = field(default_factory=list)
    effective: date | None = None

    @property
    def tax_total(self):
        return sum((amount for _, amount in self.taxes), ZERO)

    @property
    def taxable(self):
        """The amount tax is computed on: the line amount less its discount."""
        return self.amount - self.discount

    @property
    def net(self):
        """Revenue of the line: discounted amount without any tax in it."""
        if self.tax_behavior == "inclusive":
            return self.taxable - self.tax_total
        return self.taxable

    @property
    def total(self):
        """What the line adds to the invoice total."""
        if self.tax_behavior == "inclusive":
            return self.taxable
        return self.taxable + self.tax_total


@dataclass
class AppliedDiscount:
    coupon_id: str
    amount: Decimal


@dataclass
class Invoice:
    customer_id: str
    subscription_id: str
    currency: str
    period_index: int
    period_start: date
    period_end: date
    lines: list = field(default_factory=list)
    discounts: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    number: str | None = None
    date: date | None = None
    due_date: date | None = None
    status: str = "draft"
    credit_applied: Decimal = ZERO
    amount_paid: Decimal = ZERO

    @property
    def subtotal(self):
        return sum((line.amount for line in self.lines), ZERO)

    @property
    def discount_total(self):
        return sum((line.discount for line in self.lines), ZERO)

    @property
    def tax_total(self):
        return sum((line.tax_total for line in self.lines), ZERO)

    @property
    def total(self):
        return sum((line.total for line in self.lines), ZERO)

    @property
    def net_total(self):
        return sum((line.net for line in self.lines), ZERO)

    @property
    def amount_due(self):
        if self.total <= 0:
            return ZERO
        return self.total - self.credit_applied

    @property
    def amount_remaining(self):
        return self.amount_due - self.amount_paid

    def tax_summary(self):
        """[(tax name, amount)] summed over lines, in first-appearance order."""
        totals = {}
        for line in self.lines:
            for name, amount in line.taxes:
                totals[name] = totals.get(name, ZERO) + amount
        return list(totals.items())

    def lines_of(self, kind):
        return [line for line in self.lines if line.kind == kind]
