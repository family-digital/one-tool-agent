import unittest
from datetime import date
from decimal import Decimal

from plantwise.atp import cumulative, discrete_atp, earliest_promise, supply_by_bucket
from plantwise.audit import audit, expired_before
from plantwise.engine import run_mrp
from plantwise.errors import PlanError
from plantwise.export import orders_rows, record_rows, to_csv
from plantwise.forecasting import exponential_smoothing, forecast_entries, moving_average, tracking_signal
from plantwise.purchasing import PriceList, requisition_lines, requisitions, spend_by_supplier

from .support import START, plant, raw_plant


class AtpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = plant()
        cls.result = run_mrp(cls.ds, START, 8)

    def test_supply(self):
        rec = self.result.record("KETTLE")
        self.assertEqual(supply_by_bucket(rec), [140, 100, 100, 100, 100, 0, 0, 0])

    def test_discrete(self):
        rec = self.result.record("KETTLE")
        self.assertEqual(discrete_atp(rec, self.ds.orders, self.result.horizon), [0, 100, 20, 100, 100, 0, 0, 0])

    def test_negative_borrows_backwards(self):
        class Rec:
            item = "KETTLE"
            receipts = [0, 0, 0, 0, 0, 0, 0, 0]
            planned = [0, 50, 0, 30, 0, 0, 0, 0]
            start_on_hand = 10

        atp = discrete_atp(Rec, self.ds.orders, self.result.horizon)
        self.assertEqual(atp, [-160, 0, 0, 30, 0, 0, 0, 0])

    def test_cumulative_and_promise(self):
        atp = [0, 100, 20, 100]
        self.assertEqual(cumulative(atp), [0, 100, 120, 220])
        self.assertEqual(earliest_promise(atp, 110), 2)
        self.assertEqual(earliest_promise(atp, 500), None)
        self.assertEqual(earliest_promise(atp, 10, from_bucket=3), 3)


class ForecastTests(unittest.TestCase):
    def test_moving_average(self):
        self.assertEqual(moving_average([10, 20, 30, 40], 2), Decimal(35))

    def test_moving_average_range(self):
        with self.assertRaises(PlanError):
            moving_average([1, 2], 3)

    def test_smoothing(self):
        self.assertEqual(exponential_smoothing([100, 120, 90], "0.5"), Decimal("100"))
        self.assertEqual(exponential_smoothing([100], "0.3", initial=80), Decimal("86.0"))

    def test_smoothing_alpha(self):
        with self.assertRaises(PlanError):
            exponential_smoothing([1], 0)

    def test_entries(self):
        entries = forecast_entries("KETTLE", "2026-03-02", 3, "99.5", "-50")
        self.assertEqual([(e["date"], e["qty"]) for e in entries], [("2026-03-02", 100), ("2026-03-09", 50)])

    def test_entries_need_monday(self):
        with self.assertRaises(PlanError):
            forecast_entries("KETTLE", "2026-03-03", 3, 10)

    def test_tracking_signal(self):
        self.assertEqual(tracking_signal([110, 90, 130], [100, 100, 100]), Decimal("1.80"))
        self.assertEqual(tracking_signal([5], [5]), Decimal("0.00"))


class PurchasingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = plant()
        cls.result = run_mrp(cls.ds, START, 8)
        cls.prices = {"LID": PriceList("Acme", [(1, "1.30"), (100, "1.20"), (500, "1.05")])}

    def test_price_breaks(self):
        pl = self.prices["LID"]
        self.assertEqual((pl.unit_price(99), pl.unit_price(100), pl.unit_price(800)), (Decimal("1.30"), Decimal("1.20"), Decimal("1.05")))

    def test_no_break(self):
        with self.assertRaises(PlanError):
            PriceList("X", [(10, "1")]).unit_price(5)

    def test_requisitions(self):
        reqs = requisitions(self.result, self.ds.items, self.prices)
        self.assertEqual({r.item for r in reqs}, {"ELEMENT", "LID", "SCREW", "STEEL"})
        lid = [r for r in reqs if r.item == "LID"][0]
        self.assertEqual((lid.qty, lid.supplier, lid.value), (150, "Acme", Decimal("180.00")))

    def test_spend(self):
        spend = spend_by_supplier(requisitions(self.result, self.ds.items, self.prices))
        self.assertEqual(list(spend), ["-", "Acme"])

    def test_lines(self):
        lines = requisition_lines(requisitions(self.result, self.ds.items, self.prices))
        self.assertTrue(all(" @ " in line for line in lines))


class AuditTests(unittest.TestCase):
    def test_clean_plant(self):
        self.assertEqual(audit(plant()), [])

    def test_problems(self):
        raw = raw_plant()
        raw["items"].append({"id": "SPARE", "lot_rule": "POQ"})
        raw["items"][2].update(min_qty=120)
        raw["lots"].append({"id": "Q1", "item": "LID", "qty": 5, "status": "hold"})
        from plantwise.loader import load_dataset

        self.assertEqual(audit(load_dataset(raw)), [
            "LID: lot Q1 on hold",
            "LID: minimum 120 is not a multiple of 50",
            "SPARE: POQ over one period is lot-for-lot",
            "SPARE: bought item without unit cost",
            "SPARE: no demand and used by no bill",
        ])

    def test_expired_before(self):
        raw = raw_plant()
        raw["lots"].append({"id": "OLD", "item": "STEEL", "qty": 5, "expiry": "2026-03-02"})
        from plantwise.loader import load_dataset

        self.assertEqual(expired_before(load_dataset(raw), date(2026, 3, 2)), ["STEEL/OLD"])


class ExportTests(unittest.TestCase):
    def test_rows(self):
        rows = record_rows(run_mrp(plant(), START, 2))
        self.assertEqual(rows[0], ["item", "row", "2026-W10", "2026-W11"])
        self.assertEqual(rows[1], ["KETTLE", "gross", 140, 100])
        self.assertEqual(len(rows), 1 + 6 * 6)

    def test_csv(self):
        self.assertEqual(to_csv([["a", 1], ["b,c", 2]]), 'a,1\n"b,c",2\n')

    def test_orders(self):
        rows = orders_rows(run_mrp(plant(), START, 2))
        self.assertEqual(rows[1], ["KETTLE", 110, "2026-03-02", "2026-02-27", "2026-W10"])
