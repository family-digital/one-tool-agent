"""A double-entry journal kept per currency (SPEC.md section 12).

Amounts are signed: debits positive, credits negative.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .errors import LedgerlineError

ZERO = Decimal(0)
ACCOUNTS = ("accounts_receivable", "cash", "customer_credit", "revenue", "tax_payable")


@dataclass(frozen=True)
class Posting:
    on: date
    ref: str
    account: str
    currency: str
    amount: Decimal


class Journal:
    def __init__(self):
        self.postings = []

    def post(self, on, ref, currency, entries):
        entries = [(acct, amt) for acct, amt in entries if amt != 0]
        if sum((amt for _, amt in entries), ZERO) != 0:
            raise LedgerlineError(f"unbalanced journal entry {ref}")
        for acct, amt in entries:
            if acct not in ACCOUNTS:
                raise LedgerlineError(f"unknown account {acct!r}")
            self.postings.append(Posting(on, ref, acct, currency, amt))

    def post_invoice(self, inv):
        total = inv.total
        receivable = "accounts_receivable" if total >= 0 else "customer_credit"
        self.post(
            inv.date,
            inv.number,
            inv.currency,
            [(receivable, total), ("revenue", -inv.net_total), ("tax_payable", -inv.tax_total)],
        )
        if inv.credit_applied:
            self.post(
                inv.date,
                inv.number,
                inv.currency,
                [("customer_credit", inv.credit_applied), ("accounts_receivable", -inv.credit_applied)],
            )

    def post_payment(self, on, customer, amount, result):
        entries = [("cash", amount)]
        for _, paid in result.applied:
            entries.append(("accounts_receivable", -paid))
        if result.credited:
            entries.append(("customer_credit", -result.credited))
        self.post(on, f"PAY-{customer.id}", customer.currency, entries)

    def balances(self, currency):
        out = {acct: ZERO for acct in ACCOUNTS}
        for p in self.postings:
            if p.currency == currency:
                out[p.account] += p.amount
        return out

    def is_balanced(self):
        currencies = {p.currency for p in self.postings}
        return all(sum(self.balances(c).values(), ZERO) == 0 for c in currencies)
