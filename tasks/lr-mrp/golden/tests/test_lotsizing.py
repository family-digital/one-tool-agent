import unittest
from decimal import Decimal

from plantwise.errors import PlanError
from plantwise.items import Item
from plantwise.lotsizing import apply_modifiers, eoq, order_quantity


class LotSizeTests(unittest.TestCase):
    def test_l4l(self):
        self.assertEqual(order_quantity(Item("A"), 37), 37)

    def test_foq_multiples(self):
        item = Item("A", lot_rule="FOQ", foq=50)
        self.assertEqual(order_quantity(item, 30), 50)
        self.assertEqual(order_quantity(item, 130), 150)

    def test_foq_without_quantity(self):
        with self.assertRaises(PlanError):
            order_quantity(Item("A", lot_rule="FOQ"), 5)

    def test_eoq_value(self):
        item = Item("A", annual_demand=1000, order_cost=Decimal(20), unit_cost=Decimal(2))
        self.assertEqual(eoq(item), 283)

    def test_eoq_exact(self):
        item = Item("A", annual_demand=800, order_cost=Decimal(25), unit_cost=Decimal(4))
        self.assertEqual(eoq(item), 200)

    def test_eoq_missing_input(self):
        self.assertEqual(eoq(Item("A", annual_demand=800, order_cost=Decimal(25))), 0)

    def test_eoq_rule(self):
        item = Item("A", lot_rule="EOQ", annual_demand=800, order_cost=Decimal(25), unit_cost=Decimal(4))
        self.assertEqual(order_quantity(item, 120), 200)
        self.assertEqual(order_quantity(item, 260), 260)

    def test_poq_covers_window(self):
        item = Item("A", lot_rule="POQ", poq_periods=3)
        self.assertEqual(order_quantity(item, 10, [10, 25]), 25)

    def test_poq_one_period(self):
        item = Item("A", lot_rule="POQ", poq_periods=1)
        self.assertEqual(order_quantity(item, 10, [10, 25, 40]), 10)

    def test_minimum_then_multiple(self):
        item = Item("A", min_qty=50, multiple=12)
        self.assertEqual(apply_modifiers(item, 10), 60)

    def test_multiple_only(self):
        self.assertEqual(apply_modifiers(Item("A", multiple=500), 501), 1000)

    def test_nothing_needed(self):
        self.assertEqual(apply_modifiers(Item("A", min_qty=50), 0), 0)
