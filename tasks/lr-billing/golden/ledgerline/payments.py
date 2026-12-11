"""Apply customer payments to open invoices (SPEC.md section 10)."""

from dataclasses import dataclass, field
from decimal import Decimal

from .errors import PaymentError
from .money import round_money, to_decimal

ZERO = Decimal(0)


@dataclass
class PaymentResult:
    applied: list = field(default_factory=list)
    credited: Decimal = ZERO


def open_invoices(invoices, customer_id, currency):
    found = [
        inv
        for inv in invoices
        if inv.customer_id == customer_id
        and inv.currency == currency
        and inv.status == "open"
        and inv.amount_remaining > 0
    ]
    return sorted(found, key=lambda inv: (inv.due_date, inv.number))


def settle(invoice, amount):
    pay = min(amount, invoice.amount_remaining)
    invoice.amount_paid += pay
    if invoice.amount_remaining == 0:
        invoice.status = "paid"
    return pay


class PaymentProcessor:
    def __init__(self, invoices, credits, journal):
        self.invoices = invoices
        self.credits = credits
        self.journal = journal

    def apply(self, customer, amount, on, invoice_number=None):
        amount = round_money(to_decimal(amount), customer.currency)
        if amount <= 0:
            raise PaymentError("payment amount must be positive")
        result = PaymentResult()
        queue = open_invoices(self.invoices, customer.id, customer.currency)
        if invoice_number is not None:
            target = [inv for inv in queue if inv.number == invoice_number]
            if not target:
                raise PaymentError(f"invoice {invoice_number} is not open for {customer.id}")
            queue = target + [inv for inv in queue if inv.number != invoice_number]
        left = amount
        for inv in queue:
            if left <= 0:
                break
            paid = settle(inv, left)
            if paid:
                result.applied.append((inv.number, paid))
                left -= paid
        if left > 0:
            self.credits.add(customer.id, left, "overpayment", on)
            result.credited = left
        self.journal.post_payment(on, customer, amount, result)
        return result
