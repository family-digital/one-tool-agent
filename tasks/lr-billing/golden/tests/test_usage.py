import unittest
from datetime import date
from decimal import Decimal as D

from ledgerline.usage import UsageLog


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.log = UsageLog()

    def test_sum(self):
        self.log.record("i", 5, "2025-01-03T10:00:00")
        self.log.record("i", 7, "2025-01-04T10:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1)), D(12))

    def test_other_items_ignored(self):
        self.log.record("i", 5, "2025-01-03T10:00:00")
        self.log.record("j", 7, "2025-01-04T10:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1)), D(5))

    def test_record_at_start_counts(self):
        self.log.record("i", 5, "2025-01-01T00:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1)), D(5))

    def test_record_before_start_excluded(self):
        self.log.record("i", 5, "2024-12-31T23:59:59")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1)), D(0))

    def test_last_second_of_period_counts(self):
        self.log.record("i", 5, "2025-01-31T23:59:59")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1)), D(5))

    def test_max(self):
        for q, day in ((3, 2), (9, 3), (4, 4)):
            self.log.record("i", q, f"2025-01-0{day}T00:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1), "max"), D(9))

    def test_last_by_timestamp(self):
        self.log.record("i", 3, "2025-01-09T00:00:00")
        self.log.record("i", 8, "2025-01-02T00:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1), "last"), D(3))

    def test_last_tie_goes_to_later_record(self):
        self.log.record("i", 3, "2025-01-09T00:00:00")
        self.log.record("i", 8, "2025-01-09T00:00:00")
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1), "last"), D(8))

    def test_duplicate_key_is_ignored(self):
        self.assertTrue(self.log.record("i", 3, "2025-01-09T00:00:00", key="k1"))
        self.assertFalse(self.log.record("i", 3, "2025-01-09T00:00:00", key="k1"))
        self.assertEqual(len(self.log), 1)

    def test_empty_aggregates_to_zero(self):
        self.assertEqual(self.log.aggregate("i", date(2025, 1, 1), date(2025, 2, 1), "max"), D(0))

    def test_negative_quantity(self):
        with self.assertRaises(ValueError):
            self.log.record("i", -1, "2025-01-09T00:00:00")
