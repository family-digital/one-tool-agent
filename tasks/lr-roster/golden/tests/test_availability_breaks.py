import unittest

from shiftwise.availability import is_available
from shiftwise.breaks import paid_hours, paid_minutes, unpaid_break

from .support import emp, shift


def weekly(**days):
    out = {i: [] for i in range(7)}
    names = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    for name, ranges in days.items():
        out[names.index(name)] = ranges
    return out


class AvailabilityTests(unittest.TestCase):
    def test_no_windows_means_always(self):
        self.assertTrue(is_available(emp(), shift()))

    def test_inside_window(self):
        e = emp(availability=weekly(tue=[(480, 1080)]))
        self.assertTrue(is_available(e, shift(day="2025-06-10")))

    def test_sticks_out(self):
        e = emp(availability=weekly(tue=[(600, 1080)]))
        self.assertFalse(is_available(e, shift(day="2025-06-10")))

    def test_two_windows_do_not_join(self):
        e = emp(availability=weekly(tue=[(480, 720), (720, 1080)]))
        self.assertFalse(is_available(e, shift(day="2025-06-10")))

    def test_overnight_window_same_day(self):
        e = emp(availability=weekly(tue=[(1200, 480)]))
        self.assertTrue(is_available(e, shift(day="2025-06-10", time="22:00-06:00")))

    def test_leave(self):
        e = emp(leave=frozenset({shift().date}))
        self.assertFalse(is_available(e, shift()))


class BreakTests(unittest.TestCase):
    def test_short_shift(self):
        self.assertEqual(unpaid_break(300), 0)

    def test_six_hours_exactly_has_no_break(self):
        self.assertEqual(unpaid_break(360), 0)

    def test_over_six_hours(self):
        self.assertEqual(unpaid_break(361), 30)

    def test_ten_hours(self):
        self.assertEqual(unpaid_break(600), 30)

    def test_over_ten_hours(self):
        self.assertEqual(unpaid_break(601), 45)

    def test_paid_minutes(self):
        self.assertEqual(paid_minutes(shift(time="09:00-17:00")), 450)

    def test_paid_hours(self):
        self.assertEqual(paid_hours(shift(time="07:00-19:00")), 11.25)
