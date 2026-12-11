import unittest
from datetime import date
from decimal import Decimal

from plantwise.abc import class_counts, classify, usage_values
from plantwise.costing import cost_breakdown, rolled_costs
from plantwise.loader import load_dataset

from .support import plant

COST_DATE = date(2026, 3, 2)


def simple_plant(**kettle):
    item = {"id": "K", "source": "make", "run_labor": "2.00", "setup_cost": "50", "costing_lot": 25,
            "overhead_rate": "0.5"}
    item.update(kettle)
    return load_dataset({
        "items": [item, {"id": "P", "unit_cost": "1.25"}, {"id": "Q", "unit_cost": "0.10"}],
        "bom": [{"parent": "K", "component": "P", "qty": 2}, {"parent": "K", "component": "Q", "qty": 3, "scrap_pct": "10"}],
    })


class CostTests(unittest.TestCase):
    def test_bought(self):
        self.assertEqual(rolled_costs(simple_plant().items, simple_plant().bom, COST_DATE)["P"], Decimal("1.2500"))

    def test_made(self):
        ds = simple_plant()
        self.assertEqual(rolled_costs(ds.items, ds.bom, COST_DATE)["K"], Decimal("8.8300"))

    def test_breakdown(self):
        ds = simple_plant()
        self.assertEqual(cost_breakdown(ds.items, ds.bom, COST_DATE, "K"), (Decimal("2.8300"), Decimal("4.0000"), Decimal("2.0000")))

    def test_no_overhead(self):
        ds = simple_plant(overhead_rate="0")
        self.assertEqual(rolled_costs(ds.items, ds.bom, COST_DATE)["K"], Decimal("6.8300"))

    def test_rounding_four_places(self):
        ds = simple_plant(setup_cost="1", costing_lot=3, overhead_rate="0")
        self.assertEqual(rolled_costs(ds.items, ds.bom, COST_DATE)["K"], Decimal("5.1633"))

    def test_effective_lines_only(self):
        ds = load_dataset({
            "items": [{"id": "K", "source": "make"}, {"id": "OLD", "unit_cost": "5"}, {"id": "NEW", "unit_cost": "7"}],
            "bom": [{"parent": "K", "component": "OLD", "qty": 1, "valid_to": "2026-06-01"},
                    {"parent": "K", "component": "NEW", "qty": 1, "valid_from": "2026-06-01"}],
        })
        self.assertEqual(rolled_costs(ds.items, ds.bom, date(2026, 5, 29))["K"], Decimal("5.0000"))
        self.assertEqual(rolled_costs(ds.items, ds.bom, date(2026, 6, 2))["K"], Decimal("7.0000"))

    def test_kettle_plant(self):
        ds = plant()
        costs = rolled_costs(ds.items, ds.bom, COST_DATE)
        self.assertEqual(costs["SCREW"], Decimal("0.0200"))
        self.assertEqual(costs["LID"], Decimal("1.2000"))


class AbcTests(unittest.TestCase):
    def test_classes(self):
        values = {"A1": Decimal(500), "B1": Decimal(300), "C1": Decimal(100), "D1": Decimal(50), "E1": Decimal(50)}
        self.assertEqual(classify(values), {"A1": "A", "B1": "A", "C1": "B", "D1": "B", "E1": "C"})

    def test_item_crossing_the_line(self):
        values = {"X": Decimal(700), "Y": Decimal(200), "Z": Decimal(100)}
        self.assertEqual(classify(values), {"X": "A", "Y": "A", "Z": "B"})

    def test_ties_by_id(self):
        values = {"B": Decimal(10), "A": Decimal(10)}
        self.assertEqual(list(classify(values)), ["A", "B"])

    def test_all_zero(self):
        self.assertEqual(classify({"A": Decimal(0), "B": Decimal(0)}), {"A": "A", "B": "A"})

    def test_usage_values(self):
        ds = simple_plant()
        ds.items["P"].annual_demand = 100
        values = usage_values(ds.items, {"K": Decimal(1), "P": Decimal(2), "Q": Decimal(3)})
        self.assertEqual(values["P"], Decimal(200))

    def test_counts(self):
        self.assertEqual(class_counts({"a": "A", "b": "C", "c": "C"}), {"A": 1, "B": 0, "C": 2})
