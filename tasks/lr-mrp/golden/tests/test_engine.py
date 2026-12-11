import unittest

from plantwise.engine import run_mrp
from plantwise.pegging import pegging_for, pegging_text, top_level_sources
from plantwise.report import planned_summary, release_summary

from .support import START, plant


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = plant()
        cls.result = run_mrp(cls.ds, START, 8)

    def test_codes(self):
        self.assertEqual(self.result.codes, {"BODY": 1, "ELEMENT": 1, "KETTLE": 0, "LID": 1, "SCREW": 2, "STEEL": 2})

    def test_kettle_record(self):
        rec = self.result.record("KETTLE")
        self.assertEqual(rec.gross, [140, 100, 100, 100, 100, 0, 0, 0])
        self.assertEqual(rec.planned, [110, 100, 100, 100, 100, 0, 0, 0])

    def test_kettle_releases(self):
        rec = self.result.record("KETTLE")
        self.assertEqual(rec.releases, [210, 100, 100, 100, 0, 0, 0, 0])

    def test_body_dependent_demand(self):
        rec = self.result.record("BODY")
        self.assertEqual(rec.gross, [210, 100, 100, 100, 0, 0, 0, 0])
        self.assertEqual(rec.planned, [200, 0, 200, 0, 0, 0, 0, 0])

    def test_steel_converted(self):
        rec = self.result.record("STEEL")
        self.assertEqual(rec.gross, [92, 92, 0, 0, 0, 0, 0, 0])
        self.assertEqual(rec.planned, [0, 84, 0, 0, 0, 0, 0, 0])

    def test_screws_from_two_levels(self):
        self.assertEqual(pegging_for(self.result, "SCREW"), [(0, "BODY", 400), (0, "KETTLE", 882), (1, "BODY", 400),
                                                             (1, "KETTLE", 420), (2, "KETTLE", 420), (3, "KETTLE", 420)])

    def test_pegging_text(self):
        self.assertEqual(pegging_text(self.result, "LID"), "2026-W10:KETTLE=210 2026-W11:KETTLE=100 2026-W12:KETTLE=100 2026-W13:KETTLE=100")

    def test_top_level_sources(self):
        self.assertEqual(top_level_sources(self.result, "STEEL"), ["KETTLE"])

    def test_unknown_record(self):
        from plantwise.errors import PlanError

        with self.assertRaises(PlanError):
            self.result.record("TOASTER")

    def test_exceptions(self):
        self.assertIn("EXPEDITE PO-E1 ELEMENT 2026-W13->2026-W10", self.result.exceptions)
        self.assertEqual(sum(1 for e in self.result.exceptions if e.startswith("RELEASE-LATE")), 5)

    def test_summaries(self):
        self.assertTrue(planned_summary(self.result).startswith("KETTLE:W10=110 KETTLE:W11=100"))
        self.assertTrue(release_summary(self.result).startswith("KETTLE@2026-02-27=110"))
