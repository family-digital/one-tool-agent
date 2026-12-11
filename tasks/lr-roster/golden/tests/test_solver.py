import unittest

from shiftwise.solver.greedy import eligible, solve
from shiftwise.solver.state import AssignmentState

from .support import dataset


def e(eid, seniority=0, **kw):
    raw = {"id": eid, "roles": ["cashier"], "rate": "20", "seniority": seniority}
    raw.update(kw)
    return raw


def s(sid, day, time="09:00-17:00", headcount=1, role="cashier"):
    return {"id": sid, "date": day, "time": time, "role": role, "headcount": headcount}


class SolverTests(unittest.TestCase):
    def test_fills_a_shift(self):
        ds = dataset([e("a")], [s("x", "2025-06-10")])
        self.assertEqual(solve(ds).assignments, {"x": ["a"]})

    def test_senior_first(self):
        ds = dataset([e("a", 1), e("b", 4)], [s("x", "2025-06-10")])
        self.assertEqual(solve(ds).employees_on("x"), ["b"])

    def test_id_breaks_ties(self):
        ds = dataset([e("b", 2), e("a", 2)], [s("x", "2025-06-10")])
        self.assertEqual(solve(ds).employees_on("x"), ["a"])

    def test_fewest_hours_first(self):
        ds = dataset([e("a", 5), e("b", 1)], [s("x", "2025-06-10"), s("y", "2025-06-11")])
        roster = solve(ds)
        self.assertEqual((roster.employees_on("x"), roster.employees_on("y")), (["a"], ["b"]))

    def test_unfilled(self):
        ds = dataset([e("a")], [s("x", "2025-06-10", headcount=2)])
        roster = solve(ds)
        self.assertEqual((roster.employees_on("x"), roster.unfilled), (["a"], {"x": 1}))

    def test_role_needed(self):
        ds = dataset([e("a")], [s("x", "2025-06-10", role="stock")])
        self.assertEqual(solve(ds).unfilled, {"x": 1})

    def test_preassigned_kept(self):
        ds = dataset([e("a", 9), e("b")], [s("x", "2025-06-10")])
        self.assertEqual(solve(ds, preassigned={"x": ["b"]}).employees_on("x"), ["b"])

    def test_preassigned_counts_toward_rules(self):
        ds = dataset([e("a", 9), e("b")], [s("x", "2025-06-10"), s("y", "2025-06-10", "18:00-22:00")])
        self.assertEqual(solve(ds, preassigned={"x": ["a"]}).employees_on("y"), ["b"])

    def test_shift_order(self):
        ds = dataset([e("a")], [s("late", "2025-06-10", "13:00-17:00"), s("early", "2025-06-10", "06:00-10:00")])
        self.assertEqual(solve(ds).unfilled, {"late": 1})

    def test_eligible_skips_already_on_shift(self):
        ds = dataset([e("a"), e("b")], [s("x", "2025-06-10", headcount=2)])
        state = AssignmentState(ds)
        state.assign("a", ds.shift("x"))
        self.assertEqual([emp.id for emp in eligible(ds, state, ds.shift("x"))], ["b"])

    def test_week_minutes(self):
        ds = dataset([e("a")], [s("x", "2025-06-10"), s("y", "2025-06-16")])
        state = AssignmentState(ds)
        state.assign("a", ds.shift("x"))
        state.assign("a", ds.shift("y"))
        self.assertEqual(state.week_minutes("a", (2025, 24)), 450)
