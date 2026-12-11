import unittest

from plantwise.engine import run_mrp

from .support import START, single_item, weekly


def record(item, weeks=6, fence=0, **kw):
    return run_mrp(single_item(item, **kw), START, weeks, fence).record("X")


class NettingTests(unittest.TestCase):
    def test_lot_for_lot(self):
        rec = record({}, lots=[{"id": "A", "qty": 25}], forecasts=weekly([10, 20, 0, 30, 0, 5]))
        self.assertEqual(rec.on_hand, [15, 0, 0, 0, 0, 0])
        self.assertEqual(rec.planned, [0, 5, 0, 30, 0, 5])

    def test_safety_stock(self):
        rec = record({"safety_stock": 10}, lots=[{"id": "A", "qty": 30}], forecasts=weekly([20, 15, 5]))
        self.assertEqual(rec.planned, [0, 15, 5, 0, 0, 0])
        self.assertEqual(rec.on_hand, [10, 10, 10, 10, 10, 10])

    def test_receipts_cover_need(self):
        rec = record({}, forecasts=weekly([0, 40]), receipts=[{"id": "P", "date": "2026-03-10", "qty": 50}])
        self.assertEqual((rec.receipts[1], rec.planned, rec.on_hand[1]), (50, [0] * 6, 10))

    def test_allocated(self):
        rec = record({"allocated": 8}, lots=[{"id": "A", "qty": 20}], forecasts=weekly([15]))
        self.assertEqual((rec.start_on_hand, rec.planned[0]), (12, 3))

    def test_expiry_mid_bucket(self):
        lots = [{"id": "OLD", "qty": 40, "expiry": "2026-03-11"}, {"id": "NEW", "qty": 10}]
        rec = record({}, lots=lots, forecasts=weekly([15, 0, 20]))
        self.assertEqual(rec.expired, [0, 0, 25, 0, 0, 0])
        self.assertEqual(rec.planned, [0, 0, 10, 0, 0, 0])

    def test_hold_lots_ignored(self):
        rec = record({}, lots=[{"id": "Q", "qty": 50, "status": "hold"}], forecasts=weekly([5]))
        self.assertEqual(rec.planned[0], 5)

    def test_release_dates(self):
        rec = record({"lead_time": 3}, forecasts=weekly([0, 0, 0, 9]))
        order = rec.orders[0]
        self.assertEqual((order.due.isoformat(), order.release.isoformat(), order.release_bucket), ("2026-03-23", "2026-03-18", 2))

    def test_release_in_the_past(self):
        rec = record({"lead_time": 2}, forecasts=weekly([9]))
        self.assertEqual((rec.orders[0].release.isoformat(), rec.releases[0]), ("2026-02-26", 9))

    def test_poq(self):
        rec = record({"lot_rule": "POQ", "poq_periods": 3}, forecasts=weekly([10, 20, 30, 40, 50, 60]))
        self.assertEqual(rec.planned, [60, 0, 0, 150, 0, 0])

    def test_fence(self):
        rec = record({}, fence=1, forecasts=weekly([50, 0, 50]), orders=[{"id": "O", "date": "2026-03-03", "qty": 20}])
        self.assertEqual(rec.gross[:3], [20, 0, 50])
