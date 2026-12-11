import unittest
from decimal import Decimal as D

from ledgerline.currency import get_currency, known_codes, quantum
from ledgerline.errors import FxError, UnknownCurrency
from ledgerline.formatting import format_amount, format_percent, format_plain
from ledgerline.fx import RateTable


class CurrencyTests(unittest.TestCase):
    def test_lookup_is_case_insensitive(self):
        self.assertEqual(get_currency("eur").code, "EUR")

    def test_unknown(self):
        with self.assertRaises(UnknownCurrency):
            get_currency("XXX")

    def test_quantum(self):
        self.assertEqual(quantum("KWD"), D("0.001"))

    def test_known_codes_sorted(self):
        self.assertEqual(known_codes(), sorted(known_codes()))


class FormattingTests(unittest.TestCase):
    def test_symbol_prefix_and_grouping(self):
        self.assertEqual(format_amount(D("1234.5"), "USD"), "$1,234.50")

    def test_negative(self):
        self.assertEqual(format_amount(D("-12"), "EUR"), "-€12.00")

    def test_code_suffix(self):
        self.assertEqual(format_amount(D("1234.5"), "KWD"), "1,234.500 KWD")

    def test_yen(self):
        self.assertEqual(format_amount(D("1234567"), "JPY"), "¥1,234,567")

    def test_plain(self):
        self.assertEqual(format_plain(D("3"), "USD"), "3.00")

    def test_percent(self):
        self.assertEqual(format_percent(D("0.0725")), "7.25%")
        self.assertEqual(format_percent(D("0.2")), "20%")


class FxTests(unittest.TestCase):
    def setUp(self):
        self.rates = RateTable({("EUR", "USD"): "1.0850", ("USD", "JPY"): "151.27"})

    def test_direct(self):
        self.assertEqual(self.rates.convert(D("100.00"), "EUR", "USD"), D("108.50"))

    def test_inverse_divides(self):
        self.assertEqual(self.rates.convert(D("108.50"), "USD", "EUR"), D("100.00"))

    def test_rounds_to_quote_currency(self):
        self.assertEqual(self.rates.convert(D("12.34"), "USD", "JPY"), D("1867"))

    def test_cross_via_usd(self):
        self.assertEqual(self.rates.convert(D("100.00"), "EUR", "JPY"), D("16413"))

    def test_same_currency(self):
        self.assertEqual(self.rates.convert(D("1.234"), "USD", "USD"), D("1.23"))

    def test_missing_rate(self):
        with self.assertRaises(FxError):
            self.rates.convert(D("1"), "GBP", "SEK")

    def test_rate_must_be_positive(self):
        with self.assertRaises(FxError):
            self.rates.set_rate("GBP", "USD", "0")
