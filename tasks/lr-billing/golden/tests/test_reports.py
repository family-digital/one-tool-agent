import unittest
from datetime import date
from decimal import Decimal as D

from ledgerline.aging import aging_report, bucket_for, format_aging
from ledgerline.mrr import mrr_report, subscription_mrr
from ledgerline.numbering import InvoiceNumberer, parse_number
from ledgerline.render import render_invoice
from ledgerline.revenue import recognize

from .support import customer, d, engine, sub


class AgingTests(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual([bucket_for(n) for n in (-3, 0, 1, 30, 31, 61, 91)],
                         ["current", "current", "1-30", "1-30", "31-60", "61-90", "90+"])

    def test_report(self):
        e = engine()
        e.add_subscription(sub())
        e.run(d("2025-03-01"))
        report = aging_report(e.invoices, d("2025-03-20"))
        self.assertEqual(report["USD"]["1-30"], D("20.00"))
        self.assertEqual(report["USD"]["31-60"], D("20.00"))
        self.assertTrue(format_aging(report).startswith("USD current=20.00 1-30=20.00 31-60=20.00"))


class RevenueTests(unittest.TestCase):
    def test_spread_over_months(self):
        e = engine()
        e.add_subscription(sub(anchor="2025-01-17", items=[{"id": "i1", "price": "basic-usd", "quantity": 31}]))
        e.run(d("2025-01-17"))
        self.assertEqual(recognize(e.invoices, "USD"), {(2025, 1): D("300.00"), (2025, 2): D("320.00")})

    def test_usage_on_last_day(self):
        e = engine()
        e.add_subscription(sub(anchor="2025-01-17", items=[{"id": "m", "price": "calls-usd"}]))
        e.usage.record("m", 1000, "2025-02-01T00:00:00")
        e.run(d("2025-02-17"))
        self.assertEqual(recognize(e.invoices, "USD"), {(2025, 2): D("15.00")})

    def test_other_currency_ignored(self):
        e = engine(customer("c1"), customer("c2", currency="EUR", country="IE", region=None))
        e.add_subscription(sub(customer_id="c2", items=[{"id": "i1", "price": "eu-net-eur"}]))
        e.run(d("2025-01-01"))
        self.assertEqual(recognize(e.invoices, "USD"), {})


class MrrTests(unittest.TestCase):
    def test_yearly_normalised(self):
        e = engine()
        s = e.add_subscription(sub(items=[{"id": "y", "price": "yearly-usd"}]))
        self.assertEqual(subscription_mrr(s, e.catalog, e.coupons, d("2025-02-01")), D("100.00"))

    def test_trial_excluded(self):
        e = engine()
        s = e.add_subscription(sub(trial_end="2025-03-01"))
        self.assertEqual(subscription_mrr(s, e.catalog, e.coupons, d("2025-02-01")), D("0"))

    def test_forever_percent_applies(self):
        e = engine()
        s = e.add_subscription(sub(coupons=[{"coupon": "P10", "period": 0}, {"coupon": "P25ONCE", "period": 0}]))
        self.assertEqual(subscription_mrr(s, e.catalog, e.coupons, d("2025-02-01")), D("18.00"))

    def test_report_converts(self):
        e = engine(customer("c1"), customer("c2", currency="EUR", country="IE", region=None))
        e.add_subscription(sub("s1"))
        e.add_subscription(sub("s2", customer_id="c2", items=[{"id": "i1", "price": "eu-net-eur"}]))
        total = mrr_report(e.subscriptions.values(), e.catalog, e.coupons, e.rates, d("2025-02-01"))
        self.assertEqual(total, D("130.00"))


class NumberingTests(unittest.TestCase):
    def test_sequence(self):
        n = InvoiceNumberer()
        self.assertEqual([n.next("INV", date(2025, 3, 1)) for _ in range(2)], ["INV-2025-00001", "INV-2025-00002"])

    def test_prefixes_are_independent(self):
        n = InvoiceNumberer()
        n.next("INV", date(2025, 3, 1))
        self.assertEqual(n.next("ACM", date(2025, 3, 1)), "ACM-2025-00001")

    def test_new_year(self):
        n = InvoiceNumberer()
        n.next("INV", date(2025, 12, 1))
        n.next("INV", date(2025, 12, 15))
        self.assertEqual(n.next("INV", date(2026, 1, 1)), "INV-2026-00001")

    def test_parse(self):
        self.assertEqual(parse_number("ACM-2025-00042"), ("ACM", 2025, 42))
        with self.assertRaises(ValueError):
            parse_number("ACM-25-42")


class RenderTests(unittest.TestCase):
    def test_render(self):
        e = engine(customer(region="CA"))
        e.add_subscription(sub())
        [inv] = e.run(d("2025-01-01"))
        text = render_invoice(inv, e.customers.get("c1"))
        self.assertIn("INVOICE INV-2025-00001", text)
        self.assertIn("CA sales tax", text)
        self.assertTrue(text.splitlines()[-1].strip().endswith("$21.45"))
