import unittest
from decimal import Decimal

from shiftwise.audit import AuditLog
from shiftwise.budget import cost_by_site, over_budget
from shiftwise.csvio import roster_from_csv, roster_to_csv
from shiftwise.demand import RoleRatio, hourly_need, hours_covered, plan, suggested_headcount
from shiftwise.errors import DataError, RosterError
from shiftwise.leave import LeaveBook, LeaveRequest
from shiftwise.models import Roster
from shiftwise.templates import expand, expand_shifts

from .support import calendar, d, dataset, shift


class TemplateTests(unittest.TestCase):
    def test_expand(self):
        out = expand([{"site": "north", "weekdays": ["mon", "tue"], "time": "07:00-15:00", "role": "cashier"}],
                     d("2025-06-09"), d("2025-06-15"))
        self.assertEqual([s["id"] for s in out], ["N0609-1", "N0610-1"])

    def test_counter_per_prefix_and_day(self):
        tpl = {"site": "north", "time": "07:00-15:00", "role": "cashier", "weekdays": ["mon"]}
        out = expand([tpl, dict(tpl, time="15:00-23:00")], d("2025-06-09"), d("2025-06-09"))
        self.assertEqual([s["id"] for s in out], ["N0609-1", "N0609-2"])

    def test_closed_on_holidays(self):
        tpl = {"site": "south", "time": "07:00-15:00", "role": "stock", "closed_on_holidays": True}
        out = expand_shifts([tpl], d("2025-08-31"), d("2025-09-02"), calendar())
        self.assertEqual([s.date for s in out], [d("2025-08-31"), d("2025-09-02")])

    def test_bad_weekday(self):
        with self.assertRaises(DataError):
            expand([{"time": "07:00-15:00", "role": "x", "weekdays": ["xyz"]}], d("2025-06-09"), d("2025-06-09"))


class DemandTests(unittest.TestCase):
    def test_hourly_need(self):
        ratio = RoleRatio("cashier", 20, 1)
        self.assertEqual([hourly_need(c, ratio) for c in (0, 20, 21, 95)], [1, 1, 2, 5])

    def test_hours_covered(self):
        self.assertEqual([h for _, h in hours_covered(shift(time="09:30-12:00"))], [9, 10, 11])

    def test_hours_covered_overnight(self):
        self.assertEqual(len(hours_covered(shift(time="22:00-02:00"))), 4)

    def test_suggested(self):
        s = shift(time="09:00-12:00")
        forecast = {("north", s.date): [0] * 9 + [10, 70, 30] + [0] * 12}
        self.assertEqual(suggested_headcount(s, forecast, {"cashier": RoleRatio("cashier", 20)}), 4)

    def test_plan_lists_changes_only(self):
        s = shift(time="09:00-12:00")
        forecast = {("north", s.date): [5] * 24}
        self.assertEqual(plan([s], forecast, {"cashier": RoleRatio("cashier", 20)}), {})


class LeaveTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([{"id": "a", "roles": ["cashier"], "rate": "20"}],
                          [{"id": "x", "date": "2025-06-10", "time": "09:00-17:00", "role": "cashier"}])
        self.book = LeaveBook(balances={"a": Decimal("16")})

    def test_cost_skips_weekends(self):
        self.assertEqual(self.book.cost(LeaveRequest("a", d("2025-06-13"), d("2025-06-16"))), Decimal("15.0"))

    def test_approved(self):
        req = LeaveRequest("a", d("2025-06-12"), d("2025-06-13"))
        self.assertEqual(self.book.decide(req, self.ds, Roster()), "approved")
        self.assertEqual(self.book.balance("a"), Decimal("1.0"))
        self.assertIn(d("2025-06-12"), self.ds.employee("a").leave)

    def test_clash(self):
        req = LeaveRequest("a", d("2025-06-10"), d("2025-06-10"))
        self.assertEqual(self.book.decide(req, self.ds, Roster({"x": ["a"]})), "refused")

    def test_balance(self):
        req = LeaveRequest("a", d("2025-06-16"), d("2025-06-20"))
        self.assertEqual(self.book.decide(req, self.ds, Roster()), "refused")
        self.assertEqual(req.reason, "not enough paid leave")

    def test_accrue(self):
        self.assertEqual(self.book.accrue("a", [self.ds.shift("x")]), Decimal("0.58"))


class BudgetCsvAuditTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([{"id": "a", "roles": ["cashier"], "rate": "20"}, {"id": "b", "roles": ["cashier"], "rate": "10"}],
                          [{"id": "x", "date": "2025-06-10", "time": "09:00-17:00", "role": "cashier"},
                           {"id": "y", "date": "2025-06-11", "time": "09:00-17:00", "role": "cashier", "site": "south"}])
        self.roster = Roster({"x": ["a"], "y": ["b"]})

    def test_cost_by_site(self):
        self.assertEqual(cost_by_site(self.ds, self.roster),
                         {("main", "2025-W24"): Decimal("150.00"), ("south", "2025-W24"): Decimal("75.00")})

    def test_over_budget(self):
        costs = cost_by_site(self.ds, self.roster)
        self.assertEqual([r[0] for r in over_budget(costs, {("main", "2025-W24"): 100})], ["main"])

    def test_csv_round_trip(self):
        text = roster_to_csv(self.roster)
        self.assertEqual(text.splitlines()[0], "shift_id,employee_id")
        self.assertEqual(roster_from_csv(text, self.ds).assignments, self.roster.assignments)

    def test_csv_errors(self):
        with self.assertRaises(DataError):
            roster_from_csv("a,b\n")
        with self.assertRaises(DataError):
            roster_from_csv("shift_id,employee_id\nzz,a\n", self.ds)

    def test_audit_replay(self):
        log = AuditLog()
        log.record("add", "x", "b", "cover")
        log.record("remove", "x", "a")
        self.assertEqual(log.replay(self.roster).employees_on("x"), ["b"])
        self.assertEqual(log.lines()[0], "add b x (cover)")

    def test_audit_bad_remove(self):
        log = AuditLog()
        log.record("remove", "y", "a")
        with self.assertRaises(RosterError):
            log.replay(self.roster)
