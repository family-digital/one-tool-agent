import unittest
from datetime import date
from decimal import Decimal

from plantwise.bom import Bom, BomLine
from plantwise.explode import component_qty, per_parent_unit

OLD = BomLine("LAMP", "BULB-A", Decimal(1), valid_to=date(2026, 3, 16))
NEW = BomLine("LAMP", "BULB-B", Decimal(1), valid_from=date(2026, 3, 16))
BASE = BomLine("LAMP", "BASE", Decimal(1))
CORD = BomLine("LAMP", "CORD", Decimal("1.5"), unit="m", scrap_pct=Decimal(4))


class EffectivityTests(unittest.TestCase):
    def test_open_line(self):
        self.assertTrue(BASE.effective(date(1999, 1, 1)))

    def test_from_inclusive(self):
        self.assertTrue(NEW.effective(date(2026, 3, 16)))
        self.assertFalse(NEW.effective(date(2026, 3, 15)))

    def test_before_end(self):
        self.assertTrue(OLD.effective(date(2026, 3, 13)))
        self.assertFalse(OLD.effective(date(2026, 3, 20)))

    def test_lines_for(self):
        bom = Bom([OLD, NEW, BASE])
        self.assertEqual([l.component for l in bom.lines_for("LAMP", date(2026, 3, 10))], ["BULB-A", "BASE"])
        self.assertEqual([l.component for l in bom.lines_for("LAMP", date(2026, 3, 18))], ["BULB-B", "BASE"])

    def test_parents_and_components(self):
        bom = Bom([OLD, NEW, BASE, BomLine("DESK", "BASE", Decimal(2))])
        self.assertEqual(bom.parents("BASE"), ["DESK", "LAMP"])
        self.assertEqual(bom.components("LAMP"), ["BASE", "BULB-A", "BULB-B"])

    def test_where_used(self):
        bom = Bom([OLD, NEW, BASE, BomLine("DESK", "BASE", Decimal(2))])
        self.assertEqual(bom.where_used("BASE", date(2026, 3, 2)), [("LAMP", 1, None), ("DESK", 2, None)])


class ComponentQuantityTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(component_qty(BASE, 40, "ea"), 40)

    def test_conversion_and_scrap(self):
        self.assertEqual(per_parent_unit(CORD, "mm"), 1500)
        self.assertEqual(component_qty(CORD, 10, "mm"), 15600)

    def test_rounds_up(self):
        line = BomLine("BODY", "STEEL", Decimal(450), unit="g", scrap_pct=Decimal(2))
        self.assertEqual(component_qty(line, 100, "kg"), 46)
