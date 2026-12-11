import unittest
from datetime import date, datetime

from ledgerline.dates import (
    add_interval,
    add_months,
    months_in_interval,
    parse_datetime,
    roll_to_business_day,
    split_by_month,
)
from ledgerline.schedule import BillingSchedule


class DateTests(unittest.TestCase):
    def test_add_months_simple(self):
        self.assertEqual(add_months(date(2025, 1, 15), 1), date(2025, 2, 15))

    def test_add_months_clamps(self):
        self.assertEqual(add_months(date(2025, 1, 31), 1), date(2025, 2, 28))

    def test_add_months_leap(self):
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))

    def test_add_months_across_year(self):
        self.assertEqual(add_months(date(2025, 11, 30), 3), date(2026, 2, 28))

    def test_add_interval_week(self):
        self.assertEqual(add_interval(date(2025, 1, 1), "week", 2), date(2025, 1, 15))

    def test_add_interval_year(self):
        self.assertEqual(add_interval(date(2024, 2, 29), "year", 1), date(2025, 2, 28))

    def test_unknown_unit(self):
        with self.assertRaises(ValueError):
            add_interval(date(2025, 1, 1), "fortnight", 1)

    def test_months_in_interval(self):
        self.assertEqual(months_in_interval("year", 2), 24)

    def test_roll_weekday_unchanged(self):
        self.assertEqual(roll_to_business_day(date(2025, 3, 5)), date(2025, 3, 5))

    def test_roll_saturday(self):
        self.assertEqual(roll_to_business_day(date(2025, 3, 8)), date(2025, 3, 10))

    def test_roll_sunday(self):
        self.assertEqual(roll_to_business_day(date(2025, 3, 9)), date(2025, 3, 10))

    def test_split_by_month(self):
        self.assertEqual(
            split_by_month(date(2025, 1, 20), date(2025, 3, 5)),
            [(2025, 1, 12), (2025, 2, 28), (2025, 3, 4)],
        )

    def test_parse_datetime_date_only(self):
        self.assertEqual(parse_datetime("2025-02-03"), datetime(2025, 2, 3))


class ScheduleTests(unittest.TestCase):
    def test_first_period(self):
        p = BillingSchedule(date(2025, 1, 15)).period(0)
        self.assertEqual((p.start, p.end, p.days), (date(2025, 1, 15), date(2025, 2, 15), 31))

    def test_later_period(self):
        p = BillingSchedule(date(2025, 1, 15)).period(13)
        self.assertEqual(p.start, date(2026, 2, 15))

    def test_month_end_anchor_first_period(self):
        p = BillingSchedule(date(2025, 1, 31)).period(0)
        self.assertEqual((p.start, p.end, p.days), (date(2025, 1, 31), date(2025, 2, 28), 28))

    def test_quarterly(self):
        p = BillingSchedule(date(2025, 1, 10), "month", 3).period(1)
        self.assertEqual((p.start, p.end), (date(2025, 4, 10), date(2025, 7, 10)))

    def test_period_containing(self):
        s = BillingSchedule(date(2025, 1, 15))
        self.assertEqual(s.period_containing(date(2025, 3, 14)).index, 1)
        self.assertIsNone(s.period_containing(date(2025, 1, 1)))

    def test_periods_until_includes_start_day(self):
        s = BillingSchedule(date(2025, 1, 15))
        self.assertEqual([p.index for p in s.periods_until(date(2025, 3, 15))], [0, 1, 2])

    def test_negative_index(self):
        with self.assertRaises(ValueError):
            BillingSchedule(date(2025, 1, 1)).period(-1)
