import unittest

from shiftwise.coverage import coverage_by_day, coverage_ratio, format_coverage
from shiftwise.errors import RosterError
from shiftwise.export import roster_grid, timesheet_lines
from shiftwise.fairness import gini, paid_hours_by_employee, weekend_shift_counts
from shiftwise.models import Roster
from shiftwise.swaps import swap, swap_problems
from shiftwise.validate import understaffed, validate_roster

from .support import dataset


def e(eid, roles=("cashier",), **kw):
    raw = {"id": eid, "roles": list(roles), "rate": "20"}
    raw.update(kw)
    return raw


def s(sid, day, time="09:00-17:00", headcount=1, role="cashier", site="north"):
    return {"id": sid, "date": day, "time": time, "role": role, "headcount": headcount, "site": site}


class ValidateTests(unittest.TestCase):
    def test_clean(self):
        ds = dataset([e("a")], [s("x", "2025-06-10")])
        self.assertEqual(validate_roster(ds, Roster({"x": ["a"]})), [])

    def test_reports_on_later_shift(self):
        ds = dataset([e("a")], [s("x", "2025-06-10", "14:00-23:00"), s("y", "2025-06-11", "07:00-12:00")])
        found = validate_roster(ds, Roster({"x": ["a"], "y": ["a"]}))
        self.assertEqual([v.short() for v in found], ["min_rest:a:y"])

    def test_sorted_by_date_then_employee(self):
        ds = dataset([e("a", roles=()), e("b", roles=())], [s("x", "2025-06-11"), s("y", "2025-06-10")])
        found = validate_roster(ds, Roster({"x": ["a"], "y": ["b"]}))
        self.assertEqual([v.short() for v in found], ["role:b:y", "role:a:x"])

    def test_understaffed(self):
        ds = dataset([e("a")], [s("x", "2025-06-10", headcount=3)])
        self.assertEqual(understaffed(ds, Roster({"x": ["a"]})), [("x", 2)])


class SwapTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([e("a"), e("b"), e("c", roles=("stock",))], [s("x", "2025-06-10"), s("y", "2025-06-10", "18:00-22:00")])
        self.roster = Roster({"x": ["a"], "y": ["b"]})

    def test_problems(self):
        self.assertEqual(swap_problems(self.ds, self.roster, "x", "a", "b"), ["one_per_day", "min_rest"])
        self.assertEqual(swap_problems(self.ds, self.roster, "x", "a", "c"), ["role"])

    def test_swap(self):
        ds = dataset([e("a"), e("b")], [s("x", "2025-06-10")])
        new = swap(ds, Roster({"x": ["a"]}), "x", "a", "b")
        self.assertEqual(new.employees_on("x"), ["b"])

    def test_original_untouched(self):
        ds = dataset([e("a"), e("b")], [s("x", "2025-06-10")])
        original = Roster({"x": ["a"]})
        swap(ds, original, "x", "a", "b")
        self.assertEqual(original.employees_on("x"), ["a"])

    def test_refused(self):
        with self.assertRaises(RosterError):
            swap(self.ds, self.roster, "x", "a", "c")

    def test_not_on_shift(self):
        with self.assertRaises(RosterError):
            swap_problems(self.ds, self.roster, "x", "b", "c")

    def test_already_on(self):
        roster = Roster({"x": ["a", "b"]})
        self.assertEqual(swap_problems(self.ds, roster, "x", "a", "b"), ["already_on_shift"])


class FairnessTests(unittest.TestCase):
    def test_gini_equal(self):
        self.assertEqual(gini([5, 5, 5]), 0)

    def test_gini_skewed(self):
        self.assertEqual(str(gini([0, 0, 10])), "0.6667")

    def test_gini_empty(self):
        self.assertEqual(gini([]), 0)

    def test_hours_include_idle(self):
        ds = dataset([e("a"), e("b")], [s("x", "2025-06-10")])
        hours = paid_hours_by_employee(ds, Roster({"x": ["a"]}))
        self.assertEqual((str(hours["a"]), hours["b"]), ("7.5", 0))

    def test_weekend_counts(self):
        ds = dataset([e("a")], [s("x", "2025-06-14"), s("y", "2025-06-16")])
        self.assertEqual(weekend_shift_counts(ds, Roster({"x": ["a"], "y": ["a"]})), {"a": 1})


class CoverageExportTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([e("a"), e("b")], [s("x", "2025-06-10", headcount=2), s("y", "2025-06-10", site="south"), s("z", "2025-06-11", "07:00-11:30")])
        self.roster = Roster({"x": ["a"], "z": ["b"]})

    def test_by_day(self):
        table = coverage_by_day(self.ds, self.roster)
        self.assertEqual(list(table.values()), [(2, 1), (1, 0), (1, 1)])

    def test_ratio(self):
        self.assertEqual(coverage_ratio(self.ds, self.roster), (2, 4))

    def test_format(self):
        self.assertEqual(format_coverage(coverage_by_day(self.ds, self.roster)).splitlines()[0], "2025-06-10 north: 1/2")

    def test_timesheet(self):
        self.assertEqual(timesheet_lines(self.ds, self.roster)[1], "b,z,2025-06-11,07:00,11:30,cashier,north")

    def test_grid(self):
        self.assertEqual(roster_grid(self.ds, self.roster)[1], "y 2025-06-10 09:00-17:00 cashier: -")
