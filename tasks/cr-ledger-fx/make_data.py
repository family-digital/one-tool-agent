"""Generator for cr-ledger-fx.

Writes data/ (a small bookkeeping package with three planted bugs, its unittest
suite, a rates table and a transactions journal) and prints the ground truth,
computed by an independent straight-line implementation and cross-checked
against the correct (unbroken) package.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import csv
import datetime as dt
import importlib
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal, ROUND_HALF_EVEN

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SEED = 20261208

SRC = {}

SRC["ledger/__init__.py"] = '''"""ledger: a small double-entry bookkeeping toolkit."""

__version__ = "2.3.1"
'''

SRC["ledger/errors.py"] = '''class LedgerError(Exception):
    """Base class for every error raised by the ledger package."""


class ParseError(LedgerError):
    """A value in an input file could not be read."""


class RateMissing(LedgerError):
    """No exchange rate is known for a currency on a date."""
'''

SRC["ledger/money.py"] = '''from decimal import Decimal, ROUND_HALF_EVEN

CENT = Decimal("0.01")


def quantize(value, places=2):
    """Round a Decimal to `places` decimals, half to even (bankers' rounding)."""
    exp = Decimal(1).scaleb(-places)
    return value.quantize(exp, rounding=ROUND_HALF_EVEN)


def fmt(value):
    """Format a Decimal with two decimals and thousands separators."""
    return "{:,.2f}".format(quantize(value))
'''

SRC["ledger/dates.py"] = '''import datetime as _dt

from .errors import ParseError


def parse_date(text):
    """Parse an ISO date (YYYY-MM-DD)."""
    s = text.strip()
    try:
        return _dt.date.fromisoformat(s)
    except ValueError as exc:
        raise ParseError("bad date {!r}: {}".format(text, exc)) from None


def in_range(day, start, end):
    """True when start <= day <= end (both bounds inclusive)."""
    return start <= day <= end
'''

SRC["ledger/amounts.py"] = '''from decimal import Decimal, InvalidOperation

from .errors import ParseError


def parse_amount(text):
    """Parse an amount as written in the journal.

    Accepted forms: "12", "12.50", "1,234.50", "-12.50" and the accounting
    form "(12.50)" / "(1,234.50)", which is negative. Surrounding blanks are
    ignored.
    """
    s = text.strip()
    if not s:
        raise ParseError("empty amount")
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    if s.startswith("-"):
        negative = not negative
        s = s[1:].strip()
    s = s.replace(",", "")
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ParseError("bad amount {!r}".format(text)) from None
    return -value if negative else value
'''

SRC["ledger/accounts.py"] = '''SEP = ":"


def split(account):
    """Split an account name into its components."""
    return [part for part in account.split(SEP) if part]


def parent(account):
    """The parent account name, or None for a top-level account."""
    parts = split(account)
    if len(parts) <= 1:
        return None
    return SEP.join(parts[:-1])


def ancestors(account):
    """Every ancestor of an account, nearest first."""
    out = []
    p = parent(account)
    while p is not None:
        out.append(p)
        p = parent(p)
    return out


def is_under(account, root):
    """True when `account` is `root` itself or one of its sub-accounts."""
    return account == root or account.startswith(root + SEP)


def normalize(account):
    """Canonical spelling: components stripped, empty components dropped."""
    return SEP.join(part.strip() for part in split(account) if part.strip())
'''

SRC["ledger/model.py"] = '''from dataclasses import dataclass
import datetime as _dt
from decimal import Decimal


@dataclass(frozen=True)
class Posting:
    txn_id: str
    date: _dt.date
    account: str
    amount: Decimal
    currency: str
    memo: str = ""
'''

SRC["ledger/fx.py"] = '''import bisect
import csv

from .dates import parse_date
from .errors import ParseError, RateMissing
from decimal import Decimal, InvalidOperation

BASE = "EUR"


class RateTable:
    """Exchange rates to the base currency (EUR).

    A rate published on a date applies from that date on, until the next
    published rate for the same currency. A day without a published rate
    (a weekend, a holiday) therefore uses the most recent earlier one.
    """

    def __init__(self):
        self._dates = {}
        self._rates = {}

    def add(self, currency, day, rate):
        dates = self._dates.setdefault(currency, [])
        rates = self._rates.setdefault(currency, [])
        i = bisect.bisect_left(dates, day)
        if i < len(dates) and dates[i] == day:
            rates[i] = rate
            return
        dates.insert(i, day)
        rates.insert(i, rate)

    def rate(self, currency, day):
        """Units of EUR for one unit of `currency` on `day`."""
        if currency == BASE:
            return Decimal(1)
        dates = self._dates.get(currency)
        if not dates:
            raise RateMissing("no rates at all for {}".format(currency))
        i = bisect.bisect_right(dates, day) - 1
        if i < 0:
            raise RateMissing("no {} rate on or before {}".format(currency, day))
        return self._rates[currency][i]

    def currencies(self):
        return sorted(self._dates)


def load_rates(path):
    """Read a rates file with columns date,currency,rate (rate = EUR per unit)."""
    table = RateTable()
    with open(path, newline="") as fh:
        for lineno, row in enumerate(csv.DictReader(fh), start=2):
            try:
                rate = Decimal(row["rate"].strip())
            except (InvalidOperation, AttributeError):
                raise ParseError("{} line {}: bad rate {!r}".format(path, lineno, row.get("rate"))) from None
            table.add(row["currency"].strip().upper(), parse_date(row["date"]), rate)
    return table
'''

SRC["ledger/reader.py"] = '''import csv

from .accounts import normalize
from .amounts import parse_amount
from .dates import parse_date
from .errors import ParseError
from .model import Posting

COLUMNS = ("txn_id", "date", "account", "amount", "currency", "memo")


def read_postings(path):
    """Read the journal: one posting per row, rows of a transaction share txn_id.

    Lines whose first field starts with '#' are comments. A blank currency
    means EUR.
    """
    out = []
    with open(path, newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        if tuple(h.strip() for h in header) != COLUMNS:
            raise ParseError("{}: unexpected header {}".format(path, header))
        for lineno, row in enumerate(reader, start=2):
            if not row or row[0].lstrip().startswith("#"):
                continue
            if len(row) != len(COLUMNS):
                raise ParseError("{} line {}: expected {} fields, got {}".format(path, lineno, len(COLUMNS), len(row)))
            txn_id, date, account, amount, currency, memo = row
            out.append(Posting(
                txn_id=txn_id.strip(),
                date=parse_date(date),
                account=normalize(account),
                amount=parse_amount(amount),
                currency=(currency.strip().upper() or "EUR"),
                memo=memo,
            ))
    return out
'''

SRC["ledger/convert.py"] = '''from .money import quantize


def to_base(posting, rates):
    """The posting's amount in EUR, rounded to the cent."""
    return quantize(posting.amount * rates.rate(posting.currency, posting.date))
'''

SRC["ledger/filters.py"] = '''from .accounts import is_under
from .dates import in_range


def by_account(postings, root):
    return [p for p in postings if is_under(p.account, root)]


def by_period(postings, start, end):
    return [p for p in postings if in_range(p.date, start, end)]
'''

SRC["ledger/aggregate.py"] = '''from collections import defaultdict
from decimal import Decimal

from .accounts import ancestors
from .convert import to_base


def balances(postings, rates):
    """EUR balance of every account, own postings only."""
    out = defaultdict(Decimal)
    for p in postings:
        out[p.account] += to_base(p, rates)
    return dict(out)


def rollup(balances_by_account):
    """Add each account's balance into all of its ancestors."""
    out = defaultdict(Decimal)
    for account, value in balances_by_account.items():
        out[account] += value
        for a in ancestors(account):
            out[a] += value
    return dict(out)
'''

SRC["ledger/validate.py"] = '''from collections import defaultdict
from decimal import Decimal


def unbalanced(postings):
    """Transaction ids whose postings do not sum to zero in each currency."""
    sums = defaultdict(Decimal)
    for p in postings:
        sums[(p.txn_id, p.currency)] += p.amount
    return sorted({txn for (txn, _), total in sums.items() if total != 0})
'''

SRC["ledger/report.py"] = '''from decimal import Decimal

from .convert import to_base
from .dates import parse_date
from .filters import by_account, by_period
from .fx import load_rates
from .reader import read_postings


def account_total(journal_path, rates_path, account, start, end):
    """Total in EUR of `account` and all its sub-accounts over [start, end].

    Each posting is converted at the rate of its own date and rounded to the
    cent before summing. Dates are ISO strings; both bounds are inclusive.
    """
    postings = read_postings(journal_path)
    rates = load_rates(rates_path)
    selected = by_period(by_account(postings, account), parse_date(start), parse_date(end))
    total = Decimal(0)
    for p in selected:
        total += to_base(p, rates)
    return total
'''

SRC["ledger/cli.py"] = '''import argparse

from .money import fmt
from .report import account_total


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ledger")
    ap.add_argument("journal")
    ap.add_argument("rates")
    ap.add_argument("account")
    ap.add_argument("start")
    ap.add_argument("end")
    args = ap.parse_args(argv)
    print(fmt(account_total(args.journal, args.rates, args.account, args.start, args.end)))
'''

# ---------------------------------------------------------------- tests
SRC["tests/__init__.py"] = ""

SRC["tests/test_money.py"] = '''import unittest
from decimal import Decimal

from ledger.money import fmt, quantize


class MoneyTest(unittest.TestCase):
    def test_quantize_half_even_down(self):
        self.assertEqual(quantize(Decimal("2.345")), Decimal("2.34"))

    def test_quantize_half_even_up(self):
        self.assertEqual(quantize(Decimal("2.355")), Decimal("2.36"))

    def test_quantize_negative(self):
        self.assertEqual(quantize(Decimal("-2.345")), Decimal("-2.34"))

    def test_quantize_places(self):
        self.assertEqual(quantize(Decimal("1.23456"), 4), Decimal("1.2346"))

    def test_fmt(self):
        self.assertEqual(fmt(Decimal("1234567.891")), "1,234,567.89")


if __name__ == "__main__":
    unittest.main()
'''

SRC["tests/test_dates.py"] = '''import datetime as dt
import unittest

from ledger.dates import in_range, parse_date
from ledger.errors import ParseError


class DatesTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_date(" 2025-02-28 "), dt.date(2025, 2, 28))

    def test_parse_bad(self):
        with self.assertRaises(ParseError):
            parse_date("2025-02-30")

    def test_in_range_inclusive(self):
        a, b = dt.date(2025, 1, 1), dt.date(2025, 12, 31)
        self.assertTrue(in_range(a, a, b))
        self.assertTrue(in_range(b, a, b))
        self.assertFalse(in_range(dt.date(2026, 1, 1), a, b))
'''

SRC["tests/test_amounts.py"] = '''import unittest
from decimal import Decimal

from ledger.amounts import parse_amount
from ledger.errors import ParseError


class AmountsTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_amount("12.50"), Decimal("12.50"))

    def test_integer(self):
        self.assertEqual(parse_amount("1200"), Decimal("1200"))

    def test_thousands(self):
        self.assertEqual(parse_amount("1,234.50"), Decimal("1234.50"))

    def test_minus(self):
        self.assertEqual(parse_amount("-7.25"), Decimal("-7.25"))

    def test_blanks(self):
        self.assertEqual(parse_amount("  3.10 "), Decimal("3.10"))

    def test_parenthesised_is_negative(self):
        self.assertEqual(parse_amount("(45.20)"), Decimal("-45.20"))

    def test_parenthesised_thousands(self):
        self.assertEqual(parse_amount("(1,045.20)"), Decimal("-1045.20"))

    def test_empty(self):
        with self.assertRaises(ParseError):
            parse_amount("  ")

    def test_garbage(self):
        with self.assertRaises(ParseError):
            parse_amount("12.5.0")
'''

SRC["tests/test_accounts.py"] = '''import unittest

from ledger.accounts import ancestors, is_under, normalize, parent, split


class AccountsTest(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split("Expenses:Food:Groceries"), ["Expenses", "Food", "Groceries"])

    def test_parent(self):
        self.assertEqual(parent("Expenses:Food:Groceries"), "Expenses:Food")
        self.assertIsNone(parent("Expenses"))

    def test_ancestors(self):
        self.assertEqual(ancestors("A:B:C"), ["A:B", "A"])

    def test_normalize(self):
        self.assertEqual(normalize(" Expenses : Food ::Groceries "), "Expenses:Food:Groceries")

    def test_is_under_self(self):
        self.assertTrue(is_under("Expenses:Food", "Expenses:Food"))

    def test_is_under_child(self):
        self.assertTrue(is_under("Expenses:Food:Groceries", "Expenses:Food"))

    def test_is_under_unrelated(self):
        self.assertFalse(is_under("Assets:Bank", "Expenses:Food"))

    def test_is_under_name_prefix_is_not_a_child(self):
        self.assertFalse(is_under("Expenses:Foodbank", "Expenses:Food"))
'''

SRC["tests/test_fx.py"] = '''import datetime as dt
import unittest
from decimal import Decimal

from ledger.errors import RateMissing
from ledger.fx import RateTable


def table():
    t = RateTable()
    t.add("USD", dt.date(2025, 3, 3), Decimal("0.92"))
    t.add("USD", dt.date(2025, 3, 4), Decimal("0.93"))
    t.add("USD", dt.date(2025, 3, 7), Decimal("0.95"))
    return t


class FxTest(unittest.TestCase):
    def test_base_currency(self):
        self.assertEqual(table().rate("EUR", dt.date(1999, 1, 1)), Decimal(1))

    def test_between_dates_uses_earlier(self):
        self.assertEqual(table().rate("USD", dt.date(2025, 3, 5)), Decimal("0.93"))

    def test_after_last(self):
        self.assertEqual(table().rate("USD", dt.date(2025, 4, 1)), Decimal("0.95"))

    def test_on_publication_date(self):
        self.assertEqual(table().rate("USD", dt.date(2025, 3, 4)), Decimal("0.93"))

    def test_on_first_date(self):
        self.assertEqual(table().rate("USD", dt.date(2025, 3, 3)), Decimal("0.92"))

    def test_before_first(self):
        with self.assertRaises(RateMissing):
            table().rate("USD", dt.date(2025, 3, 2))

    def test_unknown_currency(self):
        with self.assertRaises(RateMissing):
            table().rate("XYZ", dt.date(2025, 3, 4))

    def test_add_replaces(self):
        t = table()
        t.add("USD", dt.date(2025, 3, 4), Decimal("0.99"))
        self.assertEqual(t.rate("USD", dt.date(2025, 3, 6)), Decimal("0.99"))

    def test_add_out_of_order(self):
        t = RateTable()
        t.add("GBP", dt.date(2025, 1, 10), Decimal("1.2"))
        t.add("GBP", dt.date(2025, 1, 5), Decimal("1.1"))
        self.assertEqual(t.rate("GBP", dt.date(2025, 1, 7)), Decimal("1.1"))
'''

SRC["tests/test_convert.py"] = '''import datetime as dt
import unittest
from decimal import Decimal

from ledger.convert import to_base
from ledger.fx import RateTable
from ledger.model import Posting


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self.rates = RateTable()
        self.rates.add("USD", dt.date(2025, 1, 1), Decimal("0.5"))
        self.rates.add("JPY", dt.date(2025, 1, 1), Decimal("0.0061"))

    def posting(self, amount, currency):
        return Posting("t1", dt.date(2025, 1, 2), "Expenses:X", Decimal(amount), currency)

    def test_eur_untouched(self):
        self.assertEqual(to_base(self.posting("12.34", "EUR"), self.rates), Decimal("12.34"))

    def test_usd(self):
        self.assertEqual(to_base(self.posting("10.01", "USD"), self.rates), Decimal("5.00"))

    def test_jpy(self):
        self.assertEqual(to_base(self.posting("1500", "JPY"), self.rates), Decimal("9.15"))
'''

SRC["tests/test_aggregate.py"] = '''import datetime as dt
import unittest
from decimal import Decimal

from ledger.aggregate import balances, rollup
from ledger.fx import RateTable
from ledger.model import Posting
from ledger.validate import unbalanced


def p(txn, account, amount, currency="EUR"):
    return Posting(txn, dt.date(2025, 6, 1), account, Decimal(amount), currency)


class AggregateTest(unittest.TestCase):
    def test_balances(self):
        b = balances([p("1", "A:B", "1.00"), p("2", "A:B", "2.00"), p("3", "A:C", "4.00")], RateTable())
        self.assertEqual(b, {"A:B": Decimal("3.00"), "A:C": Decimal("4.00")})

    def test_rollup(self):
        r = rollup({"A:B": Decimal("3"), "A:C": Decimal("4"), "A": Decimal("1")})
        self.assertEqual(r["A"], Decimal("8"))
        self.assertEqual(r["A:B"], Decimal("3"))

    def test_unbalanced(self):
        ps = [p("1", "A", "5"), p("1", "B", "-5"), p("2", "A", "5"), p("2", "B", "-4")]
        self.assertEqual(unbalanced(ps), ["2"])
'''

SRC["tests/test_report.py"] = '''import os
import tempfile
import unittest
from decimal import Decimal

from ledger.reader import read_postings
from ledger.report import account_total

JOURNAL = """txn_id,date,account,amount,currency,memo
# opening
T1,2025-03-03,Expenses:Food:Groceries,20.00,USD,market
T1,2025-03-03,Liabilities:Card,-20.00,USD,market
T2,2025-03-04,Expenses:Food,"1,000",,catering
T2,2025-03-04,Assets:Bank,"(1,000)",,catering
T3,2025-03-08,Expenses:Food:Restaurants,(10.00),USD,refund
T3,2025-03-08,Liabilities:Card,10.00,USD,refund
T4,2025-03-04,Expenses:Foodbank,50.00,,donation
T4,2025-03-04,Assets:Bank,-50.00,,donation
T5,2024-12-31,Expenses:Food:Groceries,99.00,,last year
T5,2024-12-31,Assets:Bank,-99.00,,last year
"""

RATES = """date,currency,rate
2025-03-03,USD,0.90
2025-03-04,USD,0.80
2025-03-07,USD,0.70
"""


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.journal = os.path.join(self.dir.name, "journal.csv")
        self.rates = os.path.join(self.dir.name, "rates.csv")
        with open(self.journal, "w") as fh:
            fh.write(JOURNAL)
        with open(self.rates, "w") as fh:
            fh.write(RATES)

    def tearDown(self):
        self.dir.cleanup()

    def test_reader_counts(self):
        self.assertEqual(len(read_postings(self.journal)), 10)

    def test_reader_default_currency(self):
        self.assertEqual(read_postings(self.journal)[2].currency, "EUR")

    def test_total(self):
        total = account_total(self.journal, self.rates, "Expenses:Food", "2025-01-01", "2025-12-31")
        self.assertEqual(total, Decimal("1011.00"))
'''

# ---------------------------------------------------------------- bugs
BUGS = [
    ("ledger/fx.py",
     "        i = bisect.bisect_right(dates, day) - 1\n",
     "        i = bisect.bisect_left(dates, day) - 1\n"),
    ("ledger/amounts.py",
     "    if s.startswith(\"-\"):\n        negative = not negative\n        s = s[1:].strip()\n",
     "    negative = s.startswith(\"-\")\n    if negative:\n        s = s[1:].strip()\n"),
    ("ledger/accounts.py",
     "    return account == root or account.startswith(root + SEP)\n",
     "    return account.startswith(root)\n"),
]


def broken(src, bugs):
    out = dict(src)
    for path, old, new in bugs:
        assert out[path].count(old) == 1, (path, old)
        out[path] = out[path].replace(old, new)
    return out


def write_tree(root, files):
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)


# ---------------------------------------------------------------- data
CURRENCIES = {"USD": 0.92, "GBP": 1.17, "CHF": 1.04, "JPY": 0.0062, "SEK": 0.087}
START = dt.date(2024, 1, 1)
END = dt.date(2026, 3, 31)


def make_rates(rng):
    rows = []
    level = dict(CURRENCIES)
    d = START
    while d <= END:
        if d.weekday() < 5 and rng.random() > 0.03:  # weekdays, some holidays
            for cur in sorted(level):
                level[cur] *= 1 + rng.gauss(0, 0.006)
                places = 6 if cur in ("JPY", "SEK") else 4
                rows.append((d.isoformat(), cur, "{:.{}f}".format(level[cur], places)))
        d += dt.timedelta(days=1)
    return rows


FOOD = ["Expenses:Food", "Expenses:Food:Groceries", "Expenses:Food:Restaurants",
        "Expenses:Food:Groceries:Organic", "Expenses:Food:Coffee"]
OTHER = ["Expenses:Foodbank", "Expenses:FoodTruckLicense", "Expenses:Transport:Fuel",
         "Expenses:Transport:Rail", "Expenses:Housing:Rent", "Expenses:Fees",
         "Expenses:Fo", "Expenses:Food Court Rent"]
FUNDING = ["Assets:Bank:Checking", "Liabilities:Card:Visa", "Liabilities:Card:Amex"]
MEMOS = ["weekly shop", "lunch, team", "dinner", "supplies", "refund", "adjustment",
         "monthly", "trip", "\"special\" order", "misc"]


def fmt_amount(rng, value, negative, currency):
    places = 0 if currency == "JPY" else 2
    text = "{:,.{}f}".format(value, places) if rng.random() < 0.6 else "{:.{}f}".format(value, places)
    if negative:
        if rng.random() < 0.55:
            return "(" + text + ")"
        return "-" + text
    return text


def make_journal(rng):
    rows = []
    n = 0
    d0 = dt.date(2024, 2, 1)
    span = (dt.date(2026, 3, 20) - d0).days
    for i in range(9000):
        n += 1
        day = d0 + dt.timedelta(days=rng.randrange(span))
        r = rng.random()
        account = rng.choice(FOOD) if r < 0.55 else rng.choice(OTHER)
        if rng.random() < 0.15:
            account = account.replace(":", " : ", 1) if rng.random() < 0.5 else account + ":"
        currency = rng.choices(["EUR", "", "USD", "GBP", "CHF", "JPY", "SEK"], [30, 10, 20, 12, 8, 10, 10])[0]
        if currency == "JPY":
            value = rng.randrange(300, 250000)
        elif rng.random() < 0.1:
            value = round(rng.uniform(1000, 9000), 2)
        else:
            value = round(rng.uniform(1, 400), 2)
        refund = rng.random() < 0.22
        fund = rng.choice(FUNDING)
        txn = "T{:05d}".format(n)
        memo = rng.choice(MEMOS)
        rows.append([txn, day.isoformat(), account, fmt_amount(rng, value, refund, currency), currency, memo])
        rows.append([txn, day.isoformat(), fund, fmt_amount(rng, value, not refund, currency), currency, memo])
        if rng.random() < 0.01:
            rows.append(["# reconciled " + day.isoformat(), "", "", "", "", ""])
    rng.shuffle(rows)
    return rows


# ---------------------------------------------------------------- independent truth
def truth(rates_rows, journal_rows, root, start, end):
    table = {}
    for d, cur, rate in rates_rows:
        table.setdefault(cur, []).append((dt.date.fromisoformat(d), Decimal(rate)))
    for cur in table:
        table[cur].sort()

    def rate(cur, day):
        if cur == "EUR":
            return Decimal(1)
        best = None
        for d, r in table[cur]:
            if d <= day:
                best = r
            else:
                break
        assert best is not None
        return best

    total = Decimal(0)
    for txn, d, account, amount, cur, memo in journal_rows:
        if txn.startswith("#"):
            continue
        acct = ":".join(p.strip() for p in account.split(":") if p.strip())
        if not (acct == root or acct.startswith(root + ":")):
            continue
        day = dt.date.fromisoformat(d)
        if not (start <= day <= end):
            continue
        s = amount.strip()
        neg = False
        if s.startswith("("):
            neg, s = True, s[1:-1]
        if s.startswith("-"):
            neg, s = (not neg), s[1:]
        value = Decimal(s.replace(",", ""))
        if neg:
            value = -value
        cur = cur.strip().upper() or "EUR"
        total += (value * rate(cur, day)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    return total


def run_package(root, journal, rates):
    for name in list(sys.modules):
        if name == "ledger" or name.startswith("ledger.") or name == "tests" or name.startswith("tests."):
            del sys.modules[name]
    sys.path.insert(0, root)
    try:
        report = importlib.import_module("ledger.report")
        value = report.account_total(journal, rates, "Expenses:Food", "2025-01-01", "2025-12-31")
        suite = unittest.defaultTestLoader.discover(os.path.join(root, "tests"), top_level_dir=root)
        result = unittest.TestResult()
        suite.run(result)
        return value, result.testsRun, len(result.failures) + len(result.errors)
    finally:
        sys.path.remove(root)


def main():
    rng = random.Random(SEED)
    rates = make_rates(rng)
    journal = make_journal(rng)
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    write_tree(DATA, broken(SRC, BUGS))
    with open(os.path.join(DATA, "rates.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "currency", "rate"])
        w.writerows(rates)
    with open(os.path.join(DATA, "journal.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["txn_id", "date", "account", "amount", "currency", "memo"])
        w.writerows(journal)

    expected = truth(rates, journal, "Expenses:Food", dt.date(2025, 1, 1), dt.date(2025, 12, 31))
    jpath, rpath = os.path.join(DATA, "journal.csv"), os.path.join(DATA, "rates.csv")
    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good")
        write_tree(good, SRC)
        value, nrun, nbad = run_package(good, jpath, rpath)
        assert nbad == 0, "correct package fails its own tests"
        assert value == expected, (value, expected)
        # every subset of the bugs must give a different number
        import itertools
        seen = {str(expected)}
        for k in range(1, len(BUGS) + 1):
            for combo in itertools.combinations(BUGS, k):
                root = os.path.join(tmp, "b%d" % len(seen))
                write_tree(root, broken(SRC, combo))
                v, _, bad = run_package(root, jpath, rpath)
                assert bad > 0
                print("  with %d bug(s) %s -> %s (failing tests: %d)" % (k, [c[0] for c in combo], v, bad), file=sys.stderr)
                assert str(v) not in seen, ("bug subset collides", combo, v)
                seen.add(str(v))
    print("tests in suite:", nrun, file=sys.stderr)
    print(expected)


if __name__ == "__main__":
    main()
