import unittest
from datetime import date

from shiftwise.ages import age_on, is_minor
from shiftwise.errors import DataError
from shiftwise.holidays import FixedHoliday, HolidayCalendar, nth_weekday, observed, rule_from_dict
from shiftwise.weeks import dates_of_week, is_weekend, parse_week, week_key, week_label, week_start

from .support import calendar, d


class WeekTests(unittest.TestCase):
    def test_week_starts_monday(self):
        self.assertEqual(week_start(d("2025-06-11")), d("2025-06-09"))
        self.assertEqual(week_start(d("2025-06-15")), d("2025-06-09"))

    def test_week_key(self):
        self.assertEqual(week_key(d("2025-06-11")), (2025, 24))

    def test_label_round_trip(self):
        self.assertEqual(parse_week(week_label((2025, 7))), (2025, 7))
        self.assertEqual(week_label((2025, 7)), "2025-W07")

    def test_dates_of_week(self):
        days = dates_of_week((2025, 24))
        self.assertEqual((days[0], days[-1]), (d("2025-06-09"), d("2025-06-15")))

    def test_weekend(self):
        self.assertTrue(is_weekend(d("2025-06-14")))
        self.assertFalse(is_weekend(d("2025-06-13")))


class AgeTests(unittest.TestCase):
    def test_day_before_birthday(self):
        self.assertEqual(age_on(d("2007-05-10"), d("2025-05-09")), 17)

    def test_after_birthday(self):
        self.assertEqual(age_on(d("2007-05-10"), d("2025-05-11")), 18)

    def test_minor(self):
        self.assertTrue(is_minor(d("2008-01-01"), d("2025-06-01")))
        self.assertFalse(is_minor(None, d("2025-06-01")))

    def test_leap_day_birthday(self):
        self.assertEqual(age_on(d("2008-02-29"), d("2025-02-28")), 16)
        self.assertEqual(age_on(d("2008-02-29"), d("2025-03-01")), 17)


class HolidayTests(unittest.TestCase):
    def test_first_monday(self):
        self.assertEqual(nth_weekday(2025, 9, 0, 1), d("2025-09-01"))

    def test_fourth_thursday(self):
        self.assertEqual(nth_weekday(2025, 11, 3, 4), d("2025-11-27"))

    def test_last_monday(self):
        self.assertEqual(nth_weekday(2027, 5, 0, -1), d("2027-05-31"))

    def test_fifth_missing(self):
        with self.assertRaises(DataError):
            nth_weekday(2025, 2, 0, 5)

    def test_bad_n(self):
        with self.assertRaises(DataError):
            nth_weekday(2025, 2, 0, 6)

    def test_sunday_observed_monday(self):
        self.assertEqual(observed(d("2025-06-22")), d("2025-06-23"))

    def test_weekday_unchanged(self):
        self.assertEqual(observed(d("2025-06-20")), d("2025-06-20"))

    def test_calendar_observes_fixed(self):
        cal = calendar()
        self.assertTrue(cal.is_holiday(d("2026-06-22")))
        self.assertFalse(cal.is_holiday(d("2026-06-21")))

    def test_not_observed_when_disabled(self):
        cal = HolidayCalendar([FixedHoliday("X", 6, 21, observe=False)])
        self.assertTrue(cal.is_holiday(d("2026-06-21")))

    def test_between(self):
        self.assertEqual(calendar().between(d("2026-01-01"), d("2026-12-31")),
                         [d("2026-01-01"), d("2026-06-22"), d("2026-09-07")])

    def test_name(self):
        self.assertEqual(calendar().name(d("2025-09-01")), "Harvest")

    def test_rule_kinds(self):
        self.assertEqual(rule_from_dict({"name": "x", "kind": "weekday", "month": 5, "weekday": "Monday", "n": 2}).weekday, 0)
        with self.assertRaises(DataError):
            rule_from_dict({"name": "x", "kind": "lunar"})
