import unittest
from decimal import Decimal

from plantwise.coverage import cover_report, short_items, weeks_of_cover
from plantwise.engine import run_mrp
from plantwise.errors import PlanError
from plantwise.items import Item
from plantwise.kanban import card_count, daily_demand, loop_stock
from plantwise.loader import load_dataset
from plantwise.record import MrpRecord
from plantwise.scenario import changed_lead_times, compare, scaled_demand, with_orders
from plantwise.summary import plan_summary

from .support import START, plant, raw_plant


class ScenarioTests(unittest.TestCase):
    def test_scaled_demand(self):
        raw = scaled_demand(raw_plant(), "1.25", items={"KETTLE"})
        self.assertEqual([f["qty"] for f in raw["forecasts"]][:2], [125, 125])
        self.assertEqual(raw["orders"][0]["qty"], 25)

    def test_scaled_demand_copy(self):
        raw = raw_plant()
        scaled_demand(raw, 2)
        self.assertEqual(raw["forecasts"][0]["qty"], 100)

    def test_negative_factor(self):
        with self.assertRaises(PlanError):
            scaled_demand(raw_plant(), -1)

    def test_lead_times(self):
        raw = changed_lead_times(raw_plant(), {"LID": 5})
        self.assertEqual(load_dataset(raw).items["LID"].lead_time, 5)
        with self.assertRaises(PlanError):
            changed_lead_times(raw_plant(), {"NOPE": 1})

    def test_compare(self):
        before = run_mrp(plant(), START, 4)
        after = run_mrp(load_dataset(with_orders(raw_plant(), [{"id": "SO9", "item": "KETTLE", "date": "2026-03-10", "qty": 150}])), START, 4)
        changes = compare(before, after)
        self.assertEqual(changes[0], "KETTLE W11 100->150")

    def test_compare_same(self):
        self.assertEqual(compare(run_mrp(plant(), START, 3), run_mrp(plant(), START, 3)), [])

    def test_compare_horizons(self):
        with self.assertRaises(PlanError):
            compare(run_mrp(plant(), START, 3), run_mrp(plant(), START, 4))


class KanbanTests(unittest.TestCase):
    def test_daily(self):
        self.assertEqual(daily_demand(Item("A", annual_demand=5000)), Decimal(20))

    def test_cards(self):
        item = Item("A", annual_demand=5000, lead_time=3)
        self.assertEqual(card_count(item, 25), 3)
        self.assertEqual(card_count(item, 25, safety_factor="0.3", review_days=1), 5)

    def test_at_least_two(self):
        self.assertEqual(card_count(Item("A", annual_demand=10, lead_time=1), 100), 2)

    def test_loop_stock(self):
        self.assertEqual(loop_stock(Item("A", annual_demand=5000, lead_time=3), 25), 75)

    def test_bad_container(self):
        with self.assertRaises(PlanError):
            card_count(Item("A"), 0)


class CoverageTests(unittest.TestCase):
    def test_weeks(self):
        rec = MrpRecord("A", 4, start_on_hand=50, gross=[20, 30, 1, 0])
        self.assertEqual(weeks_of_cover(rec), 2)

    def test_report(self):
        report = cover_report(run_mrp(plant(), START, 4))
        self.assertEqual(report["KETTLE"], 0)
        self.assertEqual(list(report)[0], "KETTLE")

    def test_short_items(self):
        self.assertIn("LID", short_items(run_mrp(plant(), START, 4), 1))


class SummaryTests(unittest.TestCase):
    def test_lines(self):
        ds = plant()
        lines = plan_summary(run_mrp(ds, START, 4), ds.items)
        self.assertEqual(lines[0], "plan 2026-W10 .. 2026-W13")
        self.assertEqual(lines[1], "level 0: KETTLE")
        self.assertTrue(lines[-1].startswith("exceptions: "))
        self.assertTrue(any(line.startswith("BODY     FOQ 200") for line in lines))
