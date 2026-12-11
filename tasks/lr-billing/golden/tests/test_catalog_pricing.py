import unittest
from decimal import Decimal as D

from ledgerline.catalog import Catalog, Product, catalog_from_dict, price_from_dict
from ledgerline.errors import CatalogError, PricingError
from ledgerline.pricing import describe_tiers, price_amount
from ledgerline.validation import validate_price

from .support import CATALOG, catalog


class CatalogTests(unittest.TestCase):
    def test_loads(self):
        cat = catalog()
        self.assertEqual(cat.price("seats-usd").scheme, "graduated")
        self.assertIsNone(cat.price("seats-usd").tiers[-1].up_to)

    def test_duplicate_product(self):
        cat = Catalog()
        cat.add_product(Product("a", "A"))
        with self.assertRaises(CatalogError):
            cat.add_product(Product("a", "A again"))

    def test_price_for_unknown_product(self):
        with self.assertRaises(CatalogError):
            catalog_from_dict({"products": [], "prices": CATALOG["prices"][:1]})

    def test_unknown_price(self):
        with self.assertRaises(CatalogError):
            catalog().price("nope")

    def test_product_for_price(self):
        self.assertEqual(catalog().product_for_price("course-usd").tax_code, "exempt")


class ValidationTests(unittest.TestCase):
    def _price(self, **kw):
        raw = {"id": "x", "product": "p", "currency": "USD"}
        raw.update(kw)
        return price_from_dict(raw)

    def test_unbounded_tier_must_be_last(self):
        price = self._price(scheme="graduated", tiers=[{"up_to": None, "unit_amount": 1}, {"up_to": 5, "unit_amount": 1}])
        with self.assertRaises(CatalogError):
            validate_price(price)

    def test_last_tier_must_be_unbounded(self):
        price = self._price(scheme="volume", tiers=[{"up_to": 5, "unit_amount": 1}])
        with self.assertRaises(CatalogError):
            validate_price(price)

    def test_bounds_increase(self):
        price = self._price(scheme="graduated", tiers=[{"up_to": 5, "unit_amount": 1}, {"up_to": 5, "unit_amount": 1}, {"unit_amount": 1}])
        with self.assertRaises(CatalogError):
            validate_price(price)

    def test_unknown_scheme(self):
        with self.assertRaises(CatalogError):
            validate_price(self._price(scheme="banded"))

    def test_package_size(self):
        with self.assertRaises(CatalogError):
            validate_price(self._price(scheme="package", package_size=0))

    def test_bad_interval(self):
        with self.assertRaises(CatalogError):
            validate_price(self._price(interval="decade"))


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.cat = catalog()

    def amount(self, price_id, qty):
        return price_amount(self.cat.price(price_id), qty)

    def test_flat(self):
        self.assertEqual(self.amount("basic-usd", 3), D("60.00"))

    def test_graduated_first_tier(self):
        self.assertEqual(self.amount("seats-usd", 4), D("40.00"))

    def test_graduated_two_tiers(self):
        self.assertEqual(self.amount("seats-usd", 8), D("89.00"))

    def test_graduated_three_tiers(self):
        self.assertEqual(self.amount("seats-usd", 26), D("221.00"))

    def test_graduated_zero(self):
        self.assertEqual(self.amount("seats-usd", 0), D("0.00"))

    def test_volume_low(self):
        self.assertEqual(self.amount("seats-vol-usd", 3), D("30.00"))

    def test_volume_at_bound(self):
        self.assertEqual(self.amount("seats-vol-usd", 20), D("175.00"))

    def test_volume_high(self):
        self.assertEqual(self.amount("seats-vol-usd", 21), D("156.00"))

    def test_volume_zero_has_no_flat_fee(self):
        self.assertEqual(self.amount("seats-vol-usd", 0), D("0.00"))

    def test_package_rounds_up(self):
        self.assertEqual(self.amount("calls-usd", 101), D("3.00"))

    def test_package_exact(self):
        self.assertEqual(self.amount("calls-usd", 300), D("4.50"))

    def test_fractional_usage(self):
        self.assertEqual(self.amount("gb-usd", D("12.345")), D("1.23"))

    def test_negative_quantity(self):
        with self.assertRaises(PricingError):
            self.amount("basic-usd", -1)

    def test_describe_tiers(self):
        self.assertEqual(describe_tiers(self.cat.price("seats-usd"))[1], "6-20: 8.00/unit + 15.00")
