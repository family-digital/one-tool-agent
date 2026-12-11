import unittest
from decimal import Decimal

from plantwise.capacity import available_hours, load_by_bucket, overloads, utilisation
from plantwise.engine import run_mrp

from .support import START, plant


class CapacityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = plant()
        cls.result = run_mrp(cls.ds, START, 8)

    def test_load(self):
        load = load_by_bucket(self.result, self.ds.items)
        self.assertEqual(load["ASSY"][:4], [Decimal("23.0"), Decimal("11.0"), Decimal("11.0"), Decimal("11.0")])
        self.assertEqual(load["PRESS"][:3], [Decimal("6.00"), Decimal("6.00"), Decimal(0)])

    def test_available(self):
        hours = available_hours(self.ds.work_centers["ASSY"], self.result.horizon)
        self.assertEqual(hours[3:6], [Decimal(40), Decimal(32), Decimal(32)])

    def test_utilisation(self):
        self.assertEqual(utilisation(self.result, self.ds.items, self.ds.work_centers)["ASSY"][:2], [Decimal("57.5"), Decimal("27.5")])

    def test_no_overloads(self):
        self.assertEqual(overloads(self.result, self.ds.items, self.ds.work_centers), [])
