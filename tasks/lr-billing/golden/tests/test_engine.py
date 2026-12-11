import unittest
from decimal import Decimal as D

from .support import customer, d, engine, sub


class BuildTests(unittest.TestCase):
    def test_first_invoice(self):
        e = engine()
        e.add_subscription(sub(items=[{"id": "i1", "price": "basic-usd", "quantity": 2}]))
        [inv] = e.run(d("2025-01-01"))
        self.assertEqual(inv.total, D("40.00"))
        self.assertEqual(inv.number, "INV-2025-00001")
        self.assertEqual(inv.status, "open")

    def test_runs_every_due_period(self):
        e = engine()
        e.add_subscription(sub())
        self.assertEqual(len(e.run(d("2025-04-01"))), 4)
        self.assertEqual(len(e.run(d("2025-04-01"))), 0)

    def test_usage_billed_in_arrears(self):
        e = engine()
        e.add_subscription(sub(items=[{"id": "i1", "price": "basic-usd"}, {"id": "m", "price": "calls-usd"}]))
        e.usage.record("m", 250, "2025-01-20T10:00:00")
        first, second = e.run(d("2025-02-01"))
        self.assertEqual(first.lines_of("usage"), [])
        self.assertEqual(second.lines_of("usage")[0].amount, D("4.50"))

    def test_trial_lines_are_zero(self):
        e = engine()
        e.add_subscription(sub(trial_end="2025-02-01"))
        first, second = e.run(d("2025-02-01"))
        self.assertEqual(first.total, D("0"))
        self.assertTrue(first.lines[0].description.endswith("(trial)"))
        self.assertEqual(second.total, D("20.00"))
        self.assertEqual(e.subscriptions["s1"].status, "active")

    def test_trial_with_coupon(self):
        e = engine()
        e.add_subscription(sub(trial_end="2025-02-01", coupons=[{"coupon": "P25ONCE", "period": 0}]))
        [first] = e.run(d("2025-01-01"))
        self.assertEqual(first.total, D("0"))
        self.assertEqual(first.discounts, [])

    def test_percent_coupon_untaxed_customer(self):
        e = engine()
        e.add_subscription(sub(coupons=[{"coupon": "P50X3", "period": 1}]))
        invoices = e.run(d("2025-03-01"))
        self.assertEqual([inv.total for inv in invoices], [D("20.00"), D("10.00"), D("10.00")])

    def test_taxed_customer(self):
        e = engine(customer(region="CA"))
        e.add_subscription(sub())
        [inv] = e.run(d("2025-01-01"))
        self.assertEqual((inv.tax_total, inv.total), (D("1.45"), D("21.45")))

    def test_exempt_product(self):
        e = engine(customer(region="CA"))
        e.add_subscription(sub(items=[{"id": "i1", "price": "course-usd"}]))
        [inv] = e.run(d("2025-01-01"))
        self.assertEqual(inv.tax_total, D("0"))

    def test_proration_on_next_invoice(self):
        e = engine()
        e.add_subscription(sub(changes=[{"item": "i1", "effective": "2025-01-11", "price": "basic-plus-usd"}]))
        first, second = e.run(d("2025-02-01"))
        self.assertEqual(len(first.lines_of("proration")), 0)
        self.assertEqual(second.total, D("45.16"))

    def test_cancel_stops_invoicing(self):
        e = engine()
        e.add_subscription(sub(cancel_at="2025-03-01"))
        self.assertEqual(len(e.run(d("2025-06-01"))), 2)

    def test_due_date_rolls_to_monday(self):
        e = engine(customer(net_terms=4))
        e.add_subscription(sub(anchor="2025-03-04"))
        [inv] = e.run(d("2025-03-04"))
        self.assertEqual(inv.due_date, d("2025-03-10"))

    def test_negative_invoice_becomes_credit(self):
        e = engine()
        e.add_subscription(sub(items=[{"id": "i1", "price": "basic-plus-usd", "quantity": 4}],
                               changes=[{"item": "i1", "effective": "2025-01-02", "price": "basic-usd", "quantity": 1}]))
        first, second = e.run(d("2025-02-01"))
        self.assertLess(second.total, 0)
        self.assertEqual(second.amount_due, D("0"))
        self.assertEqual(e.credit_balance("c1"), -second.total)

    def test_opening_order_is_by_date_then_id(self):
        e = engine()
        e.add_subscription(sub("s2", anchor="2025-01-01"))
        e.add_subscription(sub("s1", anchor="2025-01-05"))
        e.add_subscription(sub("s0", anchor="2025-01-05"))
        self.assertEqual([inv.subscription_id for inv in e.run(d("2025-01-31"))], ["s2", "s0", "s1"])
