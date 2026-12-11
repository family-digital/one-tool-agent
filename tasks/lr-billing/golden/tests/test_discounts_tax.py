import unittest
from datetime import date
from decimal import Decimal as D

from ledgerline.coupons import Coupon
from ledgerline.discounts import apply_discounts, ordered_coupons
from ledgerline.errors import LedgerlineError, TaxError
from ledgerline.invoice import InvoiceLine
from ledgerline.tax import REVERSE_CHARGE_NOTE, customer_components, is_reverse_charge, line_taxes
from ledgerline.taxrates import TaxComponent, TaxTable

from .support import coupons, customer


def line(amount, product="basic", kind="recurring"):
    return InvoiceLine(kind, "x", product, "i", "p", D(1), D(amount), date(2025, 1, 1), date(2025, 2, 1))


class CouponTests(unittest.TestCase):
    def test_once(self):
        c = coupons().get("P25ONCE")
        self.assertTrue(c.active_for(2, 2))
        self.assertFalse(c.active_for(2, 3))

    def test_repeating_inside_window(self):
        c = coupons().get("P50X3")
        self.assertFalse(c.active_for(1, 0))
        self.assertTrue(c.active_for(1, 2))
        self.assertFalse(c.active_for(1, 9))

    def test_forever(self):
        self.assertTrue(coupons().get("P10").active_for(0, 120))

    def test_needs_one_kind(self):
        with self.assertRaises(LedgerlineError):
            Coupon("bad", percent_off=D(5), amount_off=D(5), currency="USD")

    def test_percent_range(self):
        with self.assertRaises(LedgerlineError):
            Coupon("bad", percent_off=D(120))

    def test_order_percent_first(self):
        book = coupons()
        ordered = ordered_coupons([book.get("A5"), book.get("P10"), book.get("SEATS20")])
        self.assertEqual([c.id for c in ordered], ["P10", "SEATS20", "A5"])


class DiscountTests(unittest.TestCase):
    def test_percent_spread_by_amount(self):
        lines = [line("30.00"), line("70.00")]
        applied = apply_discounts(lines, [coupons().get("P10")], "USD")
        self.assertEqual([l.discount for l in lines], [D("3.00"), D("7.00")])
        self.assertEqual(applied[0].amount, D("10.00"))

    def test_amount_after_percent(self):
        book = coupons()
        lines = [line("50.00")]
        apply_discounts(lines, [book.get("A5"), book.get("P10")], "USD")
        self.assertEqual(lines[0].discount, D("10.00"))

    def test_applies_to(self):
        lines = [line("50.00"), line("40.00", product="seats")]
        apply_discounts(lines, [coupons().get("SEATS20")], "USD")
        self.assertEqual([l.discount for l in lines], [D("0"), D("8.00")])

    def test_proration_lines_not_discounted(self):
        lines = [line("50.00"), line("-20.00", kind="proration")]
        apply_discounts(lines, [coupons().get("P10")], "USD")
        self.assertEqual(lines[1].discount, D("0"))

    def test_amount_coupon_currency(self):
        with self.assertRaises(LedgerlineError):
            apply_discounts([line("50.00")], [coupons().get("A5")], "EUR")


class TaxTests(unittest.TestCase):
    def test_exclusive_single(self):
        comps = TaxTable().components("US", "CA")
        self.assertEqual(line_taxes(D("100.00"), comps, "exclusive", "USD"), [("CA sales tax", D("7.25"))])

    def test_exclusive_two_components_not_compound(self):
        comps = TaxTable().components("CA", "QC")
        self.assertEqual(line_taxes(D("100.00"), comps, "exclusive", "CAD"), [("GST", D("5.00")), ("QST", D("9.98"))])

    def test_compound(self):
        comps = (TaxComponent("A", D("0.10")), TaxComponent("B", D("0.05"), compound=True))
        self.assertEqual(line_taxes(D("100.00"), comps, "exclusive", "USD"), [("A", D("10.00")), ("B", D("5.50"))])

    def test_inclusive_extracts(self):
        comps = TaxTable().components("DE")
        self.assertEqual(line_taxes(D("119.00"), comps, "inclusive", "EUR"), [("VAT", D("19.00"))])

    def test_inclusive_needs_single_tax(self):
        with self.assertRaises(TaxError):
            line_taxes(D("10.00"), TaxTable().components("US", "NY"), "inclusive", "USD")

    def test_region_fallback(self):
        self.assertEqual(TaxTable().components("FR", "IDF")[0].rate, D("0.20"))

    def test_unknown_jurisdiction(self):
        with self.assertRaises(TaxError):
            TaxTable().components("ZZ")

    def test_negative_line(self):
        comps = TaxTable().components("US", "CA")
        self.assertEqual(line_taxes(D("-40.00"), comps, "exclusive", "USD"), [("CA sales tax", D("-2.90"))])

    def test_reverse_charge(self):
        c = customer(country="DE", region=None, vat_id="DE123")
        self.assertTrue(is_reverse_charge(c, "IE"))
        self.assertEqual(customer_components(c, TaxTable())[1], REVERSE_CHARGE_NOTE)

    def test_no_reverse_charge_domestic(self):
        self.assertFalse(is_reverse_charge(customer(country="IE", region=None, vat_id="IE1"), "IE"))

    def test_no_reverse_charge_outside_eu(self):
        self.assertFalse(is_reverse_charge(customer(country="GB", region=None, vat_id="GB1"), "IE"))

    def test_exempt(self):
        comps, note = customer_components(customer(tax_exempt=True), TaxTable())
        self.assertEqual(comps, ())
        self.assertIsNotNone(note)
