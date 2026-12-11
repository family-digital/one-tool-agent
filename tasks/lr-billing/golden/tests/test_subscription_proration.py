import unittest
from datetime import date
from decimal import Decimal as D

from ledgerline.errors import SubscriptionError
from ledgerline.proration import proration_factor, proration_lines
from ledgerline.schedule import Period
from ledgerline.validation import validate_subscription

from .support import catalog, sub


class SubscriptionTests(unittest.TestCase):
    def test_items_at_applies_changes(self):
        s = sub(changes=[{"item": "i1", "effective": "2025-01-10", "quantity": 3}])
        self.assertEqual(s.items_at(date(2025, 1, 9))[0].quantity, 1)
        self.assertEqual(s.items_at(date(2025, 1, 10))[0].quantity, 3)

    def test_item_before_and_after(self):
        s = sub(changes=[
            {"item": "i1", "effective": "2025-01-10", "quantity": 3},
            {"item": "i1", "effective": "2025-01-20", "price": "basic-plus-usd"},
        ])
        second = s.ordered_changes()[1]
        self.assertEqual((s.item_before(second).quantity, s.item_before(second).price_id), (3, "basic-usd"))
        self.assertEqual(s.item_after(second).price_id, "basic-plus-usd")

    def test_trial_status(self):
        s = sub(trial_end="2025-02-01")
        self.assertEqual(s.status, "trialing")

    def test_validation_mixed_interval(self):
        s = sub(items=[{"id": "a", "price": "basic-usd"}, {"id": "b", "price": "yearly-usd"}])
        with self.assertRaises(SubscriptionError):
            validate_subscription(s, catalog())

    def test_validation_currency_change(self):
        s = sub(changes=[{"item": "i1", "effective": "2025-01-10", "price": "eu-net-eur"}])
        with self.assertRaises(SubscriptionError):
            validate_subscription(s, catalog())

    def test_validation_unknown_item(self):
        s = sub(changes=[{"item": "zz", "effective": "2025-01-10", "quantity": 2}])
        with self.assertRaises(SubscriptionError):
            validate_subscription(s, catalog())


class ProrationTests(unittest.TestCase):
    def test_factor(self):
        p = Period(1, date(2025, 2, 28), date(2025, 3, 31))
        self.assertEqual(proration_factor(p, date(2025, 3, 10)), D(21) / D(31))

    def test_factor_last_day(self):
        p = Period(0, date(2025, 1, 1), date(2025, 2, 1))
        self.assertEqual(proration_factor(p, date(2025, 1, 31)), D(1) / D(31))

    def test_upgrade_lines(self):
        s = sub(changes=[{"item": "i1", "effective": "2025-01-11", "price": "basic-plus-usd"}])
        lines = proration_lines(s, Period(0, date(2025, 1, 1), date(2025, 2, 1)), catalog())
        self.assertEqual([l.amount for l in lines], [D("-13.55"), D("23.71")])
        self.assertEqual(lines[0].period_start, date(2025, 1, 11))

    def test_change_on_period_start_not_prorated(self):
        s = sub(changes=[{"item": "i1", "effective": "2025-02-01", "quantity": 4}])
        self.assertEqual(proration_lines(s, Period(0, date(2025, 1, 1), date(2025, 2, 1)), catalog()), [])

    def test_no_proration_in_trial(self):
        s = sub(trial_end="2025-02-01", changes=[{"item": "i1", "effective": "2025-01-11", "quantity": 4}])
        self.assertEqual(proration_lines(s, Period(0, date(2025, 1, 1), date(2025, 2, 1)), catalog()), [])

    def test_metered_items_not_prorated(self):
        s = sub(items=[{"id": "m", "price": "calls-usd"}], changes=[{"item": "m", "effective": "2025-01-11", "quantity": 4}])
        self.assertEqual(proration_lines(s, Period(0, date(2025, 1, 1), date(2025, 2, 1)), catalog()), [])
