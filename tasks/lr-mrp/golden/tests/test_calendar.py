import unittest
from datetime import date

from plantwise.calendar import WorkCalendar
from plantwise.errors import PlanError
from plantwise.horizon import Horizon

from .support import EASTER, START

CAL = WorkCalendar(EASTER)


class CalendarTests(unittest.TestCase):
    def test_weekends_and_holidays(self):
        self.assertTrue(CAL.is_working(date(2026, 4, 2)))
        self.assertFalse(CAL.is_working(date(2026, 4, 3)))
        self.assertFalse(CAL.is_working(date(2026, 4, 4)))
        self.assertFalse(CAL.is_working(date(2026, 4, 6)))

    def test_next_and_previous_working(self):
        self.assertEqual(CAL.next_working(date(2026, 4, 3)), date(2026, 4, 7))
        self.assertEqual(CAL.previous_working(date(2026, 4, 6)), date(2026, 4, 2))
        self.assertEqual(CAL.next_working(date(2026, 3, 2)), date(2026, 3, 2))

    def test_subtract_over_a_weekend(self):
        self.assertEqual(CAL.subtract_working_days(date(2026, 3, 9), 1), date(2026, 3, 6))
        self.assertEqual(CAL.subtract_working_days(date(2026, 3, 9), 5), date(2026, 3, 2))

    def test_subtract_zero(self):
        self.assertEqual(CAL.subtract_working_days(date(2026, 3, 11), 0), date(2026, 3, 11))

    def test_subtract_negative(self):
        with self.assertRaises(PlanError):
            CAL.subtract_working_days(date(2026, 3, 11), -1)

    def test_add_skips_holidays(self):
        self.assertEqual(CAL.add_working_days(date(2026, 4, 2), 1), date(2026, 4, 7))
        self.assertEqual(CAL.add_working_days(date(2026, 3, 6), 3), date(2026, 3, 11))

    def test_working_days_between(self):
        self.assertEqual(CAL.working_days_between(date(2026, 3, 30), date(2026, 4, 12)), 8)

    def test_custom_week(self):
        six = WorkCalendar((), ("Mon", "tue", "wed", "thu", "fri", "saturday"))
        self.assertTrue(six.is_working(date(2026, 3, 7)))
        self.assertEqual(six.subtract_working_days(date(2026, 3, 9), 1), date(2026, 3, 7))

    def test_bad_weekday(self):
        with self.assertRaises(PlanError):
            WorkCalendar((), ("mon", "funday"))

    def test_bad_holiday(self):
        with self.assertRaises(PlanError):
            WorkCalendar(["2026-02-30"])


class HorizonTests(unittest.TestCase):
    def setUp(self):
        self.h = Horizon(START, 8, CAL)

    def test_start_must_be_monday(self):
        with self.assertRaises(PlanError):
            Horizon(date(2026, 3, 3), 4, CAL)

    def test_weeks_positive(self):
        with self.assertRaises(PlanError):
            Horizon(START, 0, CAL)

    def test_bucket_of(self):
        self.assertEqual(self.h.bucket_of(date(2026, 2, 20)), 0)
        self.assertEqual(self.h.bucket_of(date(2026, 3, 8)), 0)
        self.assertEqual(self.h.bucket_of(date(2026, 3, 9)), 1)
        self.assertEqual(self.h.bucket_of(date(2026, 4, 26)), 7)
        self.assertIsNone(self.h.bucket_of(date(2026, 4, 27)))

    def test_due_dates(self):
        self.assertEqual(self.h.due_date(0), date(2026, 3, 2))
        self.assertEqual(self.h.due_date(5), date(2026, 4, 7))

    def test_labels(self):
        self.assertEqual(self.h.label(0), "2026-W10")
        self.assertEqual(self.h.labels()[-1], "2026-W17")

    def test_working_days_per_bucket(self):
        self.assertEqual([self.h.working_days(t) for t in (3, 4, 5)], [5, 4, 4])

    def test_end(self):
        self.assertEqual(self.h.end, date(2026, 4, 27))
