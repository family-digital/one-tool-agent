import unittest
from datetime import date
from decimal import Decimal

from plantwise.errors import PlanError
from plantwise.indented import explode_levels, indented_bill, summarized_bill

from .support import plant

ON = date(2026, 3, 2)


class IndentedBillTests(unittest.TestCase):
    def setUp(self):
        self.ds = plant()

    def test_levels(self):
        rows = explode_levels(self.ds.bom, self.ds.items, "KETTLE", ON)
        self.assertEqual([(d, c) for d, c, _ in rows], [(1, "BODY"), (2, "STEEL"), (2, "SCREW"), (1, "LID"), (1, "ELEMENT"), (1, "SCREW")])

    def test_text(self):
        lines = indented_bill(self.ds.bom, self.ds.items, "KETTLE", ON, 10)
        self.assertEqual(lines[:3], [".BODY 10 ea", "..STEEL 4.59 kg", "..SCREW 20 ea"])
        self.assertEqual(lines[-1], ".SCREW 42 ea")

    def test_summary(self):
        totals = summarized_bill(self.ds.bom, self.ds.items, "KETTLE", ON, 10)
        self.assertEqual(totals["SCREW"], Decimal(62))
        self.assertEqual(list(totals), ["BODY", "ELEMENT", "LID", "SCREW", "STEEL"])

    def test_bought_item_has_no_lines(self):
        self.assertEqual(explode_levels(self.ds.bom, self.ds.items, "LID", ON), [])

    def test_unknown_top(self):
        with self.assertRaises(PlanError):
            explode_levels(self.ds.bom, self.ds.items, "TOASTER", ON)
