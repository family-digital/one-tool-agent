import unittest
from datetime import date

from plantwise.inventory import Lot, StockPool, on_hand


def pool():
    return StockPool([
        Lot("L2", "M", 30, date(2026, 3, 20)),
        Lot("L1", "M", 20, date(2026, 3, 12)),
        Lot("L3", "M", 50, None),
        Lot("L4", "M", 99, date(2026, 3, 30), "hold"),
    ])


class StockPoolTests(unittest.TestCase):
    def test_total_ignores_hold(self):
        self.assertEqual(pool().total(), 100)

    def test_take_earliest_expiry_first(self):
        p = pool()
        p.take(25)
        self.assertEqual(p.dated, [[date(2026, 3, 20), "L2", 25]])
        self.assertEqual(p.undated, 50)

    def test_expire(self):
        p = pool()
        self.assertEqual(p.expire(date(2026, 3, 16)), 20)
        self.assertEqual(p.total(), 80)

    def test_expire_after_partial_use(self):
        p = pool()
        p.take(45)
        self.assertEqual(p.expire(date(2026, 3, 23)), 5)

    def test_shortage(self):
        p = pool()
        p.take(130)
        self.assertEqual((p.total(), p.undated), (-30, -30))

    def test_copy_is_independent(self):
        p = pool()
        twin = p.copy()
        twin.take(60)
        self.assertEqual(p.total(), 100)

    def test_on_hand(self):
        lots = [Lot("A", "M", 5), Lot("B", "M", 6, None, "hold"), Lot("C", "N", 7)]
        self.assertEqual(on_hand(lots, "M"), 5)
