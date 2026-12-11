import unittest
from decimal import Decimal

from plantwise.bom import Bom, BomLine
from plantwise.errors import PlanError
from plantwise.lowlevel import levels, low_level_codes, planning_order


def bom(*pairs):
    return Bom([BomLine(p, c, Decimal(1)) for p, c in pairs])


class LowLevelTests(unittest.TestCase):
    def test_chain(self):
        codes = low_level_codes(["A", "B", "C"], bom(("A", "B"), ("B", "C")))
        self.assertEqual(codes, {"A": 0, "B": 1, "C": 2})

    def test_deepest_use_wins(self):
        codes = low_level_codes(["TOP", "SUB", "NUT"], bom(("TOP", "SUB"), ("TOP", "NUT"), ("SUB", "NUT")))
        self.assertEqual(codes["NUT"], 2)

    def test_unused_items_are_level_zero(self):
        self.assertEqual(low_level_codes(["Z"], bom()), {"Z": 0})

    def test_cycle(self):
        with self.assertRaises(PlanError) as ctx:
            low_level_codes(["A", "B"], bom(("A", "B"), ("B", "A")))
        self.assertIn("bill of material cycle: ", str(ctx.exception))

    def test_planning_order(self):
        codes = {"B": 1, "A": 1, "TOP": 0, "C": 2}
        self.assertEqual(planning_order(codes), ["TOP", "A", "B", "C"])

    def test_levels(self):
        self.assertEqual(levels({"B": 1, "A": 1, "TOP": 0}), {0: ["TOP"], 1: ["A", "B"]})
