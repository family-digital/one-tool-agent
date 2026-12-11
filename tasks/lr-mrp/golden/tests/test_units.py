import unittest
from decimal import Decimal

from plantwise.errors import PlanError
from plantwise.units import check_unit, convert, dimension, factor


class UnitTests(unittest.TestCase):
    def test_mass(self):
        self.assertEqual(factor("kg", "g"), 1000)
        self.assertEqual(factor("g", "kg"), Decimal("0.001"))

    def test_count(self):
        self.assertEqual(convert(2, "dozen", "ea"), 24)
        self.assertEqual(convert(3, "box50", "pair"), 75)

    def test_same_unit(self):
        self.assertEqual(convert(7, "ea", "ea"), 7)

    def test_across_dimensions(self):
        with self.assertRaises(PlanError) as ctx:
            factor("kg", "l")
        self.assertIn("cannot convert kg to l", str(ctx.exception))

    def test_unknown(self):
        with self.assertRaises(PlanError):
            check_unit("stone", "item X.unit")

    def test_dimension(self):
        self.assertEqual(dimension("ml"), "volume")

    def test_length(self):
        self.assertEqual(convert(Decimal("2.5"), "m", "mm"), 2500)
