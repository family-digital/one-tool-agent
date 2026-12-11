import unittest
from decimal import Decimal

from plantwise.errors import PlanError
from plantwise.fifo import fifo_value


class FifoTests(unittest.TestCase):
    def test_oldest_first(self):
        tx = [("in", 10, "2.00"), ("in", 10, "3.00"), ("out", 15)]
        self.assertEqual(fifo_value(tx), (Decimal("35.00"), 5, Decimal("15.00")))

    def test_exact_layer(self):
        tx = [("in", 4, "1.50"), ("out", 4), ("in", 2, "2.25")]
        self.assertEqual(fifo_value(tx), (Decimal("6.00"), 2, Decimal("4.50")))

    def test_too_much(self):
        with self.assertRaises(PlanError) as ctx:
            fifo_value([("in", 1, "1"), ("out", 2)])
        self.assertIn("transaction 2", str(ctx.exception))

    def test_unknown(self):
        with self.assertRaises(PlanError):
            fifo_value([("move", 1)])

    def test_bad_receipt(self):
        with self.assertRaises(PlanError):
            fifo_value([("in", 0, "1")])
