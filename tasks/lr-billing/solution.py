"""Reference solution for lr-billing.

Reads the shipped data/ tree (never golden/ or ground_truth.json), repairs
it in memory with the fixes below, checks that the whole unittest suite then
passes, runs data/probes.py and prints the answer object as one JSON line.
Nothing is written to disk.

    python -I solution.py
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
PACKAGE = "ledgerline"

# ---- in-memory harness (shared by make_data.py and solution.py) ----------
# Loads a package, its tests and probes.py from a {relative path: source}
# dict, without writing anything to disk, and runs probes and tests.

import contextlib
import importlib
import importlib.abc
import importlib.util
import io
import os
import sys
import unittest


def read_tree(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for fn in sorted(filenames):
            if fn.endswith(".pyc"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            with open(path, encoding="utf-8") as fh:
                out[rel] = fh.read()
    return out


class MemoryFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, sources, root):
        self.root = root
        self.modules = {}
        for rel, text in sources.items():
            if not rel.endswith(".py"):
                continue
            parts = rel[:-3].split("/")
            is_pkg = parts[-1] == "__init__"
            if is_pkg:
                parts = parts[:-1]
            self.modules[".".join(parts)] = (rel, text, is_pkg)

    def find_spec(self, fullname, path=None, target=None):
        entry = self.modules.get(fullname)
        if entry is None:
            return None
        rel, _, is_pkg = entry
        spec = importlib.util.spec_from_loader(fullname, self, origin=os.path.join(self.root, rel), is_package=is_pkg)
        spec.has_location = True
        return spec

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        rel, text, _ = self.modules[module.__name__]
        exec(compile(text, os.path.join(self.root, rel), "exec"), module.__dict__)


def _purge(tops):
    for name in list(sys.modules):
        if any(name == t or name.startswith(t + ".") for t in tops):
            del sys.modules[name]


def evaluate(sources, root, tops, with_tests=True):
    """Run probes (and the unittest suite) of a source tree held in memory.

    Returns (answers, failing test ids or None, number of tests run).
    """
    finder = MemoryFinder(sources, root)
    tops = list(tops) + ["tests", "probes", "run_tests"]
    saved_path = list(sys.path)
    _purge(tops)
    sys.meta_path.insert(0, finder)
    importlib.invalidate_caches()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            probes = importlib.import_module("probes")
            answers = probes.run_probes()
        failed, total = None, 0
        if with_tests:
            names = sorted(n for n in finder.modules if n.startswith("tests.test_"))
            suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in names)
            result = unittest.TestResult()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                suite.run(result)
            failed = sorted(t.id() for t, _ in result.failures + result.errors)
            total = result.testsRun
    finally:
        sys.meta_path.remove(finder)
        _purge(tops)
        sys.path[:] = saved_path
    return answers, failed, total


def apply_edits(sources, edits, label):
    """Apply exact (path, old, new) replacements; each old must occur exactly once."""
    out = dict(sources)
    for path, old, new in edits:
        if path not in out:
            raise SystemExit(f"{label}: file {path} not found")
        count = out[path].count(old)
        if count != 1:
            raise SystemExit(f"{label}: expected exactly one match in {path}, found {count}: {old[:60]!r}")
        out[path] = out[path].replace(old, new)
    return out
# ---- end of harness --------------------------------------------------------

# (file, defective text, repaired text) -- one per defect, SPEC section in the note.
FIXES = [
    # 4.2: period k is computed from the anchor, not chained from period k-1.
    (
        "ledgerline/schedule.py",
        "        start = self.anchor\n"
        "        for _ in range(index):\n"
        "            start = add_interval(start, self.unit, self.count)\n"
        "        return start\n",
        "        return add_interval(self.anchor, self.unit, self.count * index)\n",
    ),
    # 5: a graduated tier only adds its flat amount when a unit falls in it.
    ("ledgerline/pricing.py", "        if quantity < lower:\n            break", "        if quantity <= lower:\n            break"),
    # 6: the first record with an idempotency key wins; later ones are dropped.
    (
        "ledgerline/usage.py",
        "            if key in self._by_key:\n"
        "                self._records[self._by_key[key]] = rec\n"
        "                return False\n",
        "            if key in self._by_key:\n                return False\n",
    ),
    # 6: the usage window is half-open.
    ("ledgerline/usage.py", "    return start <= ts <= end\n", "    return start <= ts < end\n"),
    # 7.3: remaining days run from the effective date to the (exclusive) period end.
    ("ledgerline/proration.py", "    remaining = (period.end - effective).days + 1\n", "    remaining = (period.end - effective).days\n"),
    # 8.2: amount coupons are capped at the eligible remaining amount.
    (
        "ledgerline/discounts.py",
        "    return round_money(coupon.amount_off, currency)\n",
        "    return min(round_money(coupon.amount_off, currency), remaining)\n",
    ),
    # 8.2: a coupon with nothing eligible is skipped.
    (
        "ledgerline/discounts.py",
        "        remaining = sum(weights, ZERO)\n        amount = coupon_amount(coupon, remaining, currency)\n",
        "        remaining = sum(weights, ZERO)\n"
        "        if remaining <= 0:\n"
        "            continue\n"
        "        amount = coupon_amount(coupon, remaining, currency)\n",
    ),
    # 8.1: a repeating coupon covers exactly N invoices.
    (
        "ledgerline/coupons.py",
        "            return period_index <= redeemed_at + self.duration_in_periods\n",
        "            return period_index < redeemed_at + self.duration_in_periods\n",
    ),
    # 9.2: inclusive tax is extracted from the amount.
    ("ledgerline/tax.py", "round_money(taxable * comp.rate, currency)", "round_money(taxable * comp.rate / (1 + comp.rate), currency)"),
    # 9.2: tax is computed on the discounted (taxable) amount.
    (
        "ledgerline/tax.py",
        "        line.taxes = line_taxes(line.amount, comps, line.tax_behavior, currency)\n",
        "        line.taxes = line_taxes(line.taxable, comps, line.tax_behavior, currency)\n",
    ),
    # 2.2: equal remainders go to the lower index.
    (
        "ledgerline/money.py",
        "    order = sorted(range(len(weights)), key=lambda i: raw[i] - shares[i])[::-1]\n",
        "    order = sorted(range(len(weights)), key=lambda i: (shares[i] - raw[i], i))\n",
    ),
    # 10.3: the sequence restarts every calendar year (and its test said otherwise).
    ("ledgerline/numbering.py", "        key = prefix\n", "        key = (prefix, on.year)\n"),
    (
        "tests/test_reports.py",
        "    def test_sequence_runs_across_years(self):\n",
        "    def test_new_year(self):\n",
    ),
    ("tests/test_reports.py", "\"INV-2026-00003\")", "\"INV-2026-00001\")"),
    # 4.3: Saturday and Sunday both move to the following Monday.
    ("ledgerline/dates.py", "        return d + timedelta(days=6 - wd)\n", "        return d + timedelta(days=7 - wd)\n"),
    # 11.1: oldest due date first.
    (
        "ledgerline/payments.py",
        "    return sorted(found, key=lambda inv: (inv.due_date, inv.number), reverse=True)\n",
        "    return sorted(found, key=lambda inv: (inv.due_date, inv.number))\n",
    ),
    # 12.3: a trial is judged by its dates, not by the stored status.
    (
        "ledgerline/mrr.py",
        "    if sub.status == \"trialing\":\n        return False\n",
        "    if sub.trial_end is not None and as_of < sub.trial_end:\n        return False\n",
    ),
]


def main():
    fixed = apply_edits(read_tree(DATA), FIXES, "fix")
    answers, failed, total = evaluate(fixed, DATA, [PACKAGE])
    if failed:
        raise SystemExit(f"repaired package still fails {len(failed)} of {total} tests: {failed}")
    print(json.dumps(answers, ensure_ascii=False, sort_keys=False))


if __name__ == "__main__":
    main()
