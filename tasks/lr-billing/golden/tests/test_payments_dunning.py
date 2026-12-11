import unittest
from decimal import Decimal as D

from ledgerline.errors import PaymentError

from .support import customer, d, engine, sub


class PaymentTests(unittest.TestCase):
    def setUp(self):
        self.e = engine()
        self.e.add_subscription(sub())
        self.invoices = self.e.run(d("2025-03-01"))

    def test_oldest_first(self):
        result = self.e.pay("c1", "30.00", d("2025-03-05"))
        self.assertEqual(result.applied, [("INV-2025-00001", D("20.00")), ("INV-2025-00002", D("10.00"))])

    def test_named_invoice_first(self):
        result = self.e.pay("c1", "20.00", d("2025-03-05"), invoice_number="INV-2025-00003")
        self.assertEqual(result.applied, [("INV-2025-00003", D("20.00"))])

    def test_overpayment_becomes_credit(self):
        result = self.e.pay("c1", "70.00", d("2025-03-05"))
        self.assertEqual(result.credited, D("10.00"))
        self.assertEqual(self.e.credit_balance("c1"), D("10.00"))
        self.assertTrue(all(inv.status == "paid" for inv in self.invoices))

    def test_credit_used_by_next_invoice(self):
        self.e.pay("c1", "70.00", d("2025-03-05"))
        [nxt] = self.e.run(d("2025-04-01"))
        self.assertEqual((nxt.credit_applied, nxt.amount_due), (D("10.00"), D("10.00")))

    def test_zero_payment(self):
        with self.assertRaises(PaymentError):
            self.e.pay("c1", "0", d("2025-03-05"))

    def test_unknown_named_invoice(self):
        with self.assertRaises(PaymentError):
            self.e.pay("c1", "5", d("2025-03-05"), invoice_number="INV-2099-00001")

    def test_ledger_balanced(self):
        self.e.pay("c1", "25.00", d("2025-03-05"))
        self.assertTrue(self.e.journal.is_balanced())
        self.assertEqual(self.e.journal.balances("USD")["accounts_receivable"], D("35.00"))


class DunningTests(unittest.TestCase):
    def setUp(self):
        self.e = engine()
        self.e.add_subscription(sub())
        self.e.run(d("2025-01-01"))

    def test_schedule(self):
        attempts = self.e.fail_payment("INV-2025-00001", d("2025-01-02"))
        self.assertEqual([a.due for a in attempts], [d("2025-01-05"), d("2025-01-09"), d("2025-01-16")])
        self.assertEqual(self.e.subscriptions["s1"].status, "past_due")

    def test_success_reactivates(self):
        self.e.fail_payment("INV-2025-00001", d("2025-01-02"))
        self.e.process_retries(d("2025-01-06"), succeed={"INV-2025-00001"})
        self.assertEqual(self.e.subscriptions["s1"].status, "active")
        self.assertEqual(self.e.find_invoice("INV-2025-00001").status, "paid")
        self.assertEqual(self.e.dunning.due(d("2025-02-01")), [])

    def test_final_failure_unpaid(self):
        self.e.fail_payment("INV-2025-00001", d("2025-01-02"))
        out = self.e.process_retries(d("2025-01-20"))
        self.assertEqual([o[1] for o in out], [1, 2, 3])
        self.assertEqual(self.e.subscriptions["s1"].status, "unpaid")

    def test_no_double_schedule(self):
        self.e.fail_payment("INV-2025-00001", d("2025-01-02"))
        self.assertEqual(self.e.fail_payment("INV-2025-00001", d("2025-01-03")), [])
