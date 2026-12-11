import unittest
from decimal import Decimal

from plantwise.errors import PlanError
from plantwise.loader import load_dataset

from .support import plant, raw_plant


def message(raw):
    with unittest.TestCase().assertRaises(PlanError) as ctx:
        load_dataset(raw)
    return str(ctx.exception)


class LoaderTests(unittest.TestCase):
    def test_loads(self):
        ds = plant()
        self.assertEqual(len(ds.items), 6)
        self.assertEqual(len(ds.bom.lines), 6)
        self.assertEqual(ds.items["STEEL"].unit, "kg")

    def test_defaults(self):
        item = plant().items["SCREW"]
        self.assertEqual((item.source, item.lot_rule, item.safety_stock, item.min_qty), ("buy", "L4L", 0, 0))
        self.assertEqual(item.holding_rate, Decimal("0.25"))

    def test_rule_any_case(self):
        raw = raw_plant()
        raw["items"][2]["lot_rule"] = "foq"
        raw["items"][2]["foq"] = 10
        self.assertEqual(load_dataset(raw).items["LID"].lot_rule, "FOQ")

    def test_unknown_rule(self):
        raw = raw_plant()
        raw["items"][2]["lot_rule"] = "LUMPY"
        self.assertEqual(message(raw), "item LID.lot_rule: unknown rule 'LUMPY'")

    def test_foq_needs_quantity(self):
        raw = raw_plant()
        raw["items"][2]["lot_rule"] = "FOQ"
        self.assertIn("item LID.foq", message(raw))

    def test_unknown_field(self):
        raw = raw_plant()
        raw["items"][0]["leadtime"] = 3
        self.assertEqual(message(raw), "item KETTLE: unknown field 'leadtime'")

    def test_whole_numbers(self):
        raw = raw_plant()
        raw["items"][0]["lead_time"] = 1.5
        self.assertIn("item KETTLE.lead_time: expected a whole number", message(raw))

    def test_duplicate_item(self):
        raw = raw_plant()
        raw["items"].append({"id": "LID"})
        self.assertEqual(message(raw), "item LID: duplicate id")

    def test_bom_unknown_component(self):
        raw = raw_plant()
        raw["bom"][2]["component"] = "XYZ"
        self.assertEqual(message(raw), "bom line 3.component: unknown item 'XYZ'")

    def test_bom_unit_dimension(self):
        raw = raw_plant()
        raw["bom"][4]["unit"] = "ml"
        self.assertIn("bom line 5.unit: ml cannot measure STEEL", message(raw))

    def test_bom_scrap_range(self):
        raw = raw_plant()
        raw["bom"][0]["scrap_pct"] = "100"
        self.assertIn("bom line 1.scrap_pct", message(raw))

    def test_bom_dates(self):
        raw = raw_plant()
        raw["bom"][0].update(valid_from="2026-04-01", valid_to="2026-04-01")
        self.assertIn("valid_to must be after valid_from", message(raw))

    def test_lot_status(self):
        raw = raw_plant()
        raw["lots"][0]["status"] = "lost"
        self.assertIn("lot S1.status", message(raw))

    def test_order_item(self):
        raw = raw_plant()
        raw["orders"][0]["item"] = "TOASTER"
        self.assertEqual(message(raw), "order SO0.item: unknown item 'TOASTER'")

    def test_bad_date(self):
        raw = raw_plant()
        raw["receipts"][0]["date"] = "2026-13-01"
        self.assertIn("receipt WO-B1.date: bad date", message(raw))

    def test_work_center_unknown(self):
        raw = raw_plant()
        raw["items"][0]["work_center"] = "PAINT"
        self.assertIn("unknown work center 'PAINT'", message(raw))

    def test_decimal_fields(self):
        self.assertEqual(plant().items["KETTLE"].overhead_rate, Decimal("0.8"))
