import unittest
from decimal import Decimal as D

from ledgerline.errors import CurrencyMismatch, LedgerlineError
from ledgerline.money import Money, allocate, from_minor, round_money, to_decimal, to_minor


class RoundingTests(unittest.TestCase):
    def test_half_up_usd(self):
        self.assertEqual(round_money(D("2.345"), "USD"), D("2.35"))

    def test_half_up_negative_goes_away_from_zero(self):
        self.assertEqual(round_money(D("-2.345"), "USD"), D("-2.35"))

    def test_jpy_has_no_decimals(self):
        self.assertEqual(round_money(D("1866.5"), "JPY"), D("1867"))

    def test_kwd_three_decimals(self):
        self.assertEqual(round_money(D("1.2345"), "KWD"), D("1.235"))

    def test_float_goes_through_str(self):
        self.assertEqual(to_decimal(0.1), D("0.1"))

    def test_bool_is_rejected(self):
        with self.assertRaises(LedgerlineError):
            to_decimal(True)

    def test_minor_units_round_trip(self):
        self.assertEqual(to_minor(D("12.34"), "USD"), 1234)
        self.assertEqual(from_minor(1234, "USD"), D("12.34"))


class AllocateTests(unittest.TestCase):
    def test_shares_add_up(self):
        shares = allocate(D("100.00"), [3, 3, 1], "USD")
        self.assertEqual(sum(shares), D("100.00"))

    def test_largest_remainder_wins(self):
        self.assertEqual(allocate(D("1.00"), [1, 2, 3], "USD"), [D("0.17"), D("0.33"), D("0.50")])

    def test_negative_total(self):
        shares = allocate(D("-10.00"), [1, 3], "USD")
        self.assertEqual(shares, [D("-2.50"), D("-7.50")])

    def test_zero_weight_gets_nothing(self):
        self.assertEqual(allocate(D("9.99"), [0, 1], "USD"), [D("0.00"), D("9.99")])

    def test_all_zero_weights_raise(self):
        with self.assertRaises(LedgerlineError):
            allocate(D("1.00"), [0, 0], "USD")

    def test_negative_weight_raises(self):
        with self.assertRaises(LedgerlineError):
            allocate(D("1.00"), [1, -1], "USD")

    def test_jpy_whole_units(self):
        self.assertEqual(allocate(D("1000"), [31, 28], "JPY"), [D("525"), D("475")])


class MoneyTests(unittest.TestCase):
    def test_rounds_on_creation(self):
        self.assertEqual(Money("1.005", "usd").amount, D("1.01"))

    def test_add_same_currency(self):
        self.assertEqual(Money("1.10", "USD") + Money("2.20", "USD"), Money("3.30", "USD"))

    def test_add_mismatch(self):
        with self.assertRaises(CurrencyMismatch):
            Money("1", "USD") + Money("1", "EUR")

    def test_multiply_rounds(self):
        self.assertEqual((Money("10.00", "USD") * D("0.3333")).amount, D("3.33"))

    def test_immutable(self):
        m = Money("1", "USD")
        with self.assertRaises(AttributeError):
            m.amount = D("2")
