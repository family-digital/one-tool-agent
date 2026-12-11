import unittest

from shiftwise.models import Roster
from shiftwise.preferences import PreferenceBook
from shiftwise.reports import hours_table, week_report

from .support import dataset


def e(eid, **kw):
    raw = {"id": eid, "roles": ["cashier"], "rate": "20"}
    raw.update(kw)
    return raw


def s(sid, day, time="09:00-17:00", site="north", headcount=1):
    return {"id": sid, "date": day, "time": time, "role": "cashier", "site": site, "headcount": headcount}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([e("a"), e("b")], [s("x", "2025-06-10", headcount=2), s("y", "2025-06-11", "09:00-13:00"),
                                             s("z", "2025-06-17")])
        self.roster = Roster({"x": ["a"], "y": ["a"], "z": ["b"]})

    def test_hours_table(self):
        self.assertEqual([(r[0], r[1], str(r[2])) for r in hours_table(self.ds, self.roster, (2025, 24))],
                         [("a", 2, "11.5")])

    def test_report_mentions_short_shift(self):
        text = week_report(self.ds, self.roster, (2025, 24))
        self.assertIn("2025-06-10 north  1/2  SHORT", text)
        self.assertIn("Open slots: 1", text)
        self.assertTrue(text.endswith("Payroll: 230.00"))

    def test_report_other_week(self):
        text = week_report(self.ds, self.roster, (2025, 25))
        self.assertIn("Open slots: 0", text)


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.ds = dataset([e("a"), e("b")], [s("x", "2025-06-14"), s("y", "2025-06-16", "22:00-06:00", site="south")])
        self.book = PreferenceBook.from_dict({
            "a": {"sites": ["north"], "days_off": ["sat"]},
            "b": {"likes_nights": False},
        })

    def test_scores(self):
        roster = Roster({"x": ["a"], "y": ["b"]})
        self.assertEqual(self.book.scores(self.ds, roster), {"a": -1, "b": -1})

    def test_unknown_employee_scores_zero(self):
        roster = Roster({"x": ["c"]})
        self.assertEqual(self.book.shift_score("c", self.ds.shift("x")), 0)
        self.assertEqual(len(roster.employees_on("x")), 1)

    def test_unhappiest(self):
        roster = Roster({"x": ["a"], "y": ["a"]})
        self.assertEqual(self.book.unhappiest(self.ds, roster, n=1), [("a", -1)])
