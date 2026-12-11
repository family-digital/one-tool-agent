"""The billing run: invoices, credit, payments and dunning (SPEC.md sections 9-10)."""

from datetime import timedelta
from decimal import Decimal

from .builder import InvoiceBuilder
from .credit import CreditBook
from .dates import roll_to_business_day
from .dunning import Dunning
from .errors import LedgerlineError
from .fx import RateTable
from .ledger import Journal
from .numbering import InvoiceNumberer
from .payments import PaymentProcessor
from .usage import UsageLog
from .validation import validate_subscription

ZERO = Decimal(0)


class BillingEngine:
    def __init__(self, catalog, customers, coupons, tax_table, rates=None, usage=None):
        self.catalog = catalog
        self.customers = customers
        self.coupons = coupons
        self.tax_table = tax_table
        self.rates = rates or RateTable()
        self.usage = usage or UsageLog()
        self.subscriptions = {}
        self.invoices = []
        self.numberer = InvoiceNumberer()
        self.credits = CreditBook()
        self.journal = Journal()
        self.dunning = Dunning()
        self.builder = InvoiceBuilder(catalog, coupons, tax_table, self.usage)
        self.payments = PaymentProcessor(self.invoices, self.credits, self.journal)

    def add_subscription(self, sub):
        validate_subscription(sub, self.catalog)
        if sub.id in self.subscriptions:
            raise LedgerlineError(f"duplicate subscription id {sub.id!r}")
        self.customers.get(sub.customer_id)
        self.subscriptions[sub.id] = sub
        return sub

    def pending_periods(self, until):
        pending = []
        for sub_id in sorted(self.subscriptions):
            sub = self.subscriptions[sub_id]
            if sub.status == "canceled":
                continue
            schedule = sub.schedule(self.catalog)
            for period in schedule.periods_until(until, sub.invoiced_through + 1):
                if not sub.is_billable(period):
                    break
                pending.append((period.start, sub.id, period))
        pending.sort(key=lambda p: (p[0], p[1]))
        return pending

    def run(self, until):
        """Invoice every period that starts on or before ``until``."""
        created = []
        for _, sub_id, period in self.pending_periods(until):
            sub = self.subscriptions[sub_id]
            customer = self.customers.get(sub.customer_id)
            invoice = self.builder.build(sub, customer, period, sub.schedule(self.catalog))
            self.finalize(invoice, customer)
            sub.invoiced_through = period.index
            if sub.status == "trialing" and not sub.in_trial(period):
                sub.set_status("active")
            created.append(invoice)
        return created

    def finalize(self, invoice, customer):
        invoice.date = invoice.period_start
        invoice.number = self.numberer.next(customer.invoice_prefix, invoice.date)
        invoice.due_date = roll_to_business_day(invoice.date + timedelta(days=customer.net_terms))
        total = invoice.total
        if total > 0:
            invoice.credit_applied = self.credits.apply(customer.id, total, invoice.number, invoice.date)
        elif total < 0:
            self.credits.add(customer.id, -total, f"credit from {invoice.number}", invoice.date)
        invoice.status = "open" if invoice.amount_remaining > 0 else "paid"
        self.invoices.append(invoice)
        self.journal.post_invoice(invoice)
        return invoice

    def find_invoice(self, number):
        for inv in self.invoices:
            if inv.number == number:
                return inv
        raise LedgerlineError(f"unknown invoice {number!r}")

    def invoices_for(self, customer_id):
        return [inv for inv in self.invoices if inv.customer_id == customer_id]

    def pay(self, customer_id, amount, on, invoice_number=None):
        customer = self.customers.get(customer_id)
        return self.payments.apply(customer, amount, on, invoice_number)

    def fail_payment(self, invoice_number, on):
        invoice = self.find_invoice(invoice_number)
        sub = self.subscriptions[invoice.subscription_id]
        return self.dunning.payment_failed(invoice, sub, on)

    def process_retries(self, on, succeed=()):
        """Run the retries due by ``on``; invoices in ``succeed`` are paid in full."""
        outcomes = []
        for attempt in self.dunning.due(on):
            if attempt.outcome is not None:
                continue
            invoice = self.find_invoice(attempt.invoice_number)
            sub = self.subscriptions[attempt.subscription_id]
            ok = attempt.invoice_number in succeed
            if ok and invoice.amount_remaining > 0:
                self.pay(invoice.customer_id, invoice.amount_remaining, attempt.due, invoice.number)
            self.dunning.resolve(attempt, ok, sub)
            outcomes.append((attempt.invoice_number, attempt.attempt, attempt.due, attempt.outcome))
        return outcomes

    def credit_balance(self, customer_id):
        return self.credits.balance(customer_id)
