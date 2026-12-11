import unittest
from datetime import date

from plantwise.calendar import WorkCalendar
from plantwise.demand import CustomerOrder, Forecast, independent_demand
from plantwise.horizon import Horizon
from plantwise.receipts import ScheduledReceipt, receipts_by_bucket, receipts_of

H = Horizon(date(2026, 3, 2), 4, WorkCalendar())
FORECASTS = [Forecast("X", date(2026, 3, 2), 50), Forecast("X", date(2026, 3, 23), 70),
             Forecast("X", date(2026, 2, 23), 99), Forecast("Y", date(2026, 3, 2), 5)]
ORDERS = [CustomerOrder("O1", "X", date(2026, 3, 3), 60), CustomerOrder("O2", "X", date(2026, 3, 24), 40),
          CustomerOrder("O0", "X", date(2026, 2, 27), 15), CustomerOrder("O9", "X", date(2026, 4, 1), 500)]


class DemandTests(unittest.TestCase):
    def test_no_fence(self):
        self.assertEqual(independent_demand("X", FORECASTS, ORDERS, H, 0), [75, 0, 0, 70])

    def test_fence(self):
        self.assertEqual(independent_demand("X", FORECASTS, ORDERS, H, 1), [75, 0, 0, 70])

    def test_long_fence(self):
        self.assertEqual(independent_demand("X", FORECASTS, ORDERS, H, 4), [75, 0, 0, 40])

    def test_other_item(self):
        self.assertEqual(independent_demand("Y", FORECASTS, ORDERS, H, 0), [5, 0, 0, 0])


class ReceiptTests(unittest.TestCase):
    RECEIPTS = [ScheduledReceipt("P2", "X", date(2026, 3, 11), 10), ScheduledReceipt("P1", "X", date(2026, 2, 20), 4),
                ScheduledReceipt("P3", "X", date(2026, 3, 11), 6), ScheduledReceipt("P4", "X", date(2026, 5, 1), 8)]

    def test_by_bucket(self):
        self.assertEqual(receipts_by_bucket(self.RECEIPTS, "X", H), [4, 16, 0, 0])

    def test_order(self):
        self.assertEqual([r.id for r in receipts_of(self.RECEIPTS, "X")], ["P1", "P2", "P3", "P4"])
