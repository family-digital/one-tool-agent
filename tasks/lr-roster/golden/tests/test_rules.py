import unittest

from shiftwise.rules import RULE_IDS, check_all, rule_by_id
from shiftwise.rules.consecutive import MaxConsecutiveDays, run_length
from shiftwise.rules.daily import OneShiftPerDay
from shiftwise.rules.hours import WeeklyHours
from shiftwise.rules.minors import MinorLimits
from shiftwise.rules.rest import MinRest, gap_between
from shiftwise.rules.role import RoleMatch

from .support import calendar, d, emp, shift


class RoleAndDayTests(unittest.TestCase):
    def test_role(self):
        self.assertIsNotNone(RoleMatch().check(emp(roles=("stock",)), shift(), [], calendar()))
        self.assertIsNone(RoleMatch().check(emp(), shift(), [], calendar()))

    def test_one_per_day(self):
        other = shift("s0", time="18:00-22:00")
        self.assertIsNotNone(OneShiftPerDay().check(emp(), shift(), [other], calendar()))

    def test_one_per_day_other_day(self):
        other = shift("s0", day="2025-06-09", time="18:00-22:00")
        self.assertIsNone(OneShiftPerDay().check(emp(), shift(), [other], calendar()))


class RestTests(unittest.TestCase):
    def test_gap(self):
        a = shift("a", day="2025-06-09", time="14:00-22:00")
        self.assertEqual(gap_between(a, shift()).total_seconds(), 11 * 3600)

    def test_short_rest(self):
        prev = shift("a", day="2025-06-09", time="15:00-23:00")
        self.assertIsNotNone(MinRest().check(emp(), shift(day="2025-06-10", time="08:00-16:00"), [prev], calendar()))

    def test_long_rest(self):
        prev = shift("a", day="2025-06-09", time="12:00-20:00")
        self.assertIsNone(MinRest().check(emp(), shift(day="2025-06-10", time="08:00-16:00"), [prev], calendar()))

    def test_rest_before_a_later_shift(self):
        later = shift("b", day="2025-06-11", time="02:00-08:00")
        self.assertIsNotNone(MinRest().check(emp(), shift(day="2025-06-10", time="12:00-20:00"), [later], calendar()))

    def test_overlap(self):
        other = shift("b", day="2025-06-09", time="22:00-10:00")
        self.assertIn("overlaps", MinRest().check(emp(), shift(), [other], calendar()))


class ConsecutiveTests(unittest.TestCase):
    def _others(self, first, count):
        return [shift(f"o{i}", day=f"2025-06-{first + i:02d}") for i in range(count)]

    def test_run_length(self):
        self.assertEqual(run_length({d("2025-06-09"), d("2025-06-11")}, d("2025-06-10")), 3)

    def test_six_days_allowed(self):
        self.assertIsNone(MaxConsecutiveDays().check(emp(), shift(day="2025-06-15"), self._others(10, 5), calendar()))

    def test_seventh_day_rejected(self):
        self.assertIsNotNone(MaxConsecutiveDays().check(emp(), shift(day="2025-06-16"), self._others(10, 6), calendar()))

    def test_gap_resets(self):
        others = self._others(2, 6) + self._others(9, 1)
        self.assertIsNone(MaxConsecutiveDays().check(emp(), shift(day="2025-06-10"), others, calendar()))

    def test_day_in_the_middle(self):
        others = self._others(5, 3) + self._others(9, 3)
        self.assertIsNotNone(MaxConsecutiveDays().check(emp(), shift(day="2025-06-08"), others, calendar()))


class HoursTests(unittest.TestCase):
    def test_under_limit(self):
        others = [shift(f"o{i}", day=f"2025-06-{9 + i:02d}") for i in range(4)]
        self.assertIsNone(WeeklyHours().check(emp(), shift(day="2025-06-13"), others, calendar()))

    def test_over_limit(self):
        e = emp(max_hours_week=30)
        others = [shift(f"o{i}", day=f"2025-06-{9 + i:02d}") for i in range(4)]
        self.assertIsNotNone(WeeklyHours().check(e, shift(day="2025-06-13"), others, calendar()))

    def test_other_week_ignored(self):
        e = emp(max_hours_week=10)
        others = [shift("o", day="2025-06-08")]
        self.assertIsNone(WeeklyHours().check(e, shift(day="2025-06-09"), others, calendar()))


class MinorTests(unittest.TestCase):
    def setUp(self):
        self.kid = emp(birth_date=d("2009-03-15"))

    def test_evening_ok(self):
        self.assertIsNone(MinorLimits().check(self.kid, shift(time="14:00-21:30"), [], calendar()))

    def test_late_evening(self):
        self.assertIsNotNone(MinorLimits().check(self.kid, shift(time="16:00-22:15"), [], calendar()))

    def test_long_shift(self):
        self.assertIsNotNone(MinorLimits().check(self.kid, shift(time="08:00-17:31"), [], calendar()))

    def test_adult_unaffected(self):
        self.assertIsNone(MinorLimits().check(emp(birth_date=d("1990-01-01")), shift(time="22:00-06:00"), [], calendar()))

    def test_week_limit(self):
        others = [shift(f"o{i}", day=f"2025-06-{9 + i:02d}", time="08:00-16:00") for i in range(5)]
        self.assertIsNotNone(MinorLimits().check(self.kid, shift(day="2025-06-14", time="10:00-16:00"), others, calendar()))


class RegistryTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(RULE_IDS[:3], ("role", "availability", "one_per_day"))
        self.assertEqual(rule_by_id("min_rest").id, "min_rest")

    def test_check_all_lists_in_rule_order(self):
        broken = check_all(emp(roles=("stock",), leave=frozenset({d("2025-06-10")})), shift(), [], calendar())
        self.assertEqual([b[0] for b in broken], ["role", "availability"])
