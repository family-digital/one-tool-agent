"""Generate data/ for lr-billing (the ledgerline billing engine).

The correct package, its tests, SPEC.md, probes.py and run_tests.py live in
golden/ next to this file.  This script

1. runs the golden test suite and probes in memory (all tests must pass) and
   takes the probe values as the ground truth;
2. plants every bug in BUGS by exact string replacement (each old string must
   occur exactly once) and writes the result to data/ from scratch;
3. re-reads data/, runs its probes and checks every probe now differs;
4. writes ground_truth.json next to itself.

    python -I make_data.py            # data/ and ground_truth.json
    python -I make_data.py --analyze  # also analysis.json: each bug's effect

Deterministic: no clocks, no randomness.  Writes no bytecode.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, "golden")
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

BUGS = [
    (
        "B1",
        "billing periods chained from the previous period start instead of the anchor (4.2)",
        [(
            "ledgerline/schedule.py",
            "        return add_interval(self.anchor, self.unit, self.count * index)\n",
            "        start = self.anchor\n"
            "        for _ in range(index):\n"
            "            start = add_interval(start, self.unit, self.count)\n"
            "        return start\n",
        )],
    ),
    (
        "B2",
        "graduated pricing adds the next tier's flat fee when the quantity ends exactly on a bound (5)",
        [("ledgerline/pricing.py", "        if quantity <= lower:\n            break", "        if quantity < lower:\n            break")],
    ),
    (
        "B3",
        "a duplicate idempotency key overwrites the first usage record instead of being dropped (6)",
        [(
            "ledgerline/usage.py",
            "            if key in self._by_key:\n                return False\n",
            "            if key in self._by_key:\n"
            "                self._records[self._by_key[key]] = rec\n"
            "                return False\n",
        )],
    ),
    (
        "B4",
        "usage window includes records stamped exactly at the period end (6)",
        [("ledgerline/usage.py", "    return start <= ts < end\n", "    return start <= ts <= end\n")],
    ),
    (
        "B5",
        "proration counts one day too many (7.3)",
        [("ledgerline/proration.py", "    remaining = (period.end - effective).days\n", "    remaining = (period.end - effective).days + 1\n")],
    ),
    (
        "B6",
        "amount coupons are not capped at the eligible remaining amount (8.2)",
        [(
            "ledgerline/discounts.py",
            "    return min(round_money(coupon.amount_off, currency), remaining)\n",
            "    return round_money(coupon.amount_off, currency)\n",
        )],
    ),
    (
        "B7",
        "repeating coupons apply to N+1 invoices (8.1)",
        [(
            "ledgerline/coupons.py",
            "            return period_index < redeemed_at + self.duration_in_periods\n",
            "            return period_index <= redeemed_at + self.duration_in_periods\n",
        )],
    ),
    (
        "B8",
        "inclusive tax computed as amount x rate instead of extracted (9.2)",
        [(
            "ledgerline/tax.py",
            "round_money(taxable * comp.rate / (1 + comp.rate), currency)",
            "round_money(taxable * comp.rate, currency)",
        )],
    ),
    (
        "B9",
        "tax computed on the undiscounted line amount (9.2)",
        [(
            "ledgerline/tax.py",
            "        line.taxes = line_taxes(line.taxable, comps, line.tax_behavior, currency)\n",
            "        line.taxes = line_taxes(line.amount, comps, line.tax_behavior, currency)\n",
        )],
    ),
    (
        "B10",
        "allocation gives tied remainders to the later share (2.2)",
        [(
            "ledgerline/money.py",
            "    order = sorted(range(len(weights)), key=lambda i: (shares[i] - raw[i], i))\n",
            "    order = sorted(range(len(weights)), key=lambda i: raw[i] - shares[i])[::-1]\n",
        )],
    ),
    (
        "B11",
        "invoice sequence never restarts at a new year; its test was changed to match (10.3)",
        [
            ("ledgerline/numbering.py", "        key = (prefix, on.year)\n", "        key = prefix\n"),
            (
                "tests/test_reports.py",
                "    def test_new_year(self):\n"
                "        n = InvoiceNumberer()\n"
                "        n.next(\"INV\", date(2025, 12, 1))\n"
                "        n.next(\"INV\", date(2025, 12, 15))\n"
                "        self.assertEqual(n.next(\"INV\", date(2026, 1, 1)), \"INV-2026-00001\")\n",
                "    def test_sequence_runs_across_years(self):\n"
                "        n = InvoiceNumberer()\n"
                "        n.next(\"INV\", date(2025, 12, 1))\n"
                "        n.next(\"INV\", date(2025, 12, 15))\n"
                "        self.assertEqual(n.next(\"INV\", date(2026, 1, 1)), \"INV-2026-00003\")\n",
            ),
        ],
    ),
    (
        "B12",
        "weekend due dates roll one day short (Saturday to Sunday, Sunday unchanged) (4.3)",
        [("ledgerline/dates.py", "        return d + timedelta(days=7 - wd)\n", "        return d + timedelta(days=6 - wd)\n")],
    ),
    (
        "B13",
        "payments settle the newest invoice first (11.1)",
        [(
            "ledgerline/payments.py",
            "    return sorted(found, key=lambda inv: (inv.due_date, inv.number))\n",
            "    return sorted(found, key=lambda inv: (inv.due_date, inv.number), reverse=True)\n",
        )],
    ),
    (
        "B14",
        "a coupon with nothing eligible crashes allocate() instead of being skipped (8.2)",
        [("ledgerline/discounts.py", "        if remaining <= 0:\n            continue\n", "")],
    ),
    (
        "B15",
        "MRR judges the trial by the stored status instead of the dates (12.3)",
        [(
            "ledgerline/mrr.py",
            "    if sub.trial_end is not None and as_of < sub.trial_end:\n        return False\n",
            "    if sub.status == \"trialing\":\n        return False\n",
        )],
    ),
]

def write_tree(root, sources):
    if os.path.isdir(root):
        shutil.rmtree(root)
    for rel in sorted(sources):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(sources[rel])


def plant_all(golden):
    buggy = golden
    for bug_id, _, edits in BUGS:
        buggy = apply_edits(buggy, edits, bug_id)
    return buggy


def analyze(golden, truth, golden_failed):
    """Effect of each bug planted alone, and of all bugs but one."""
    report = {"single": {}, "all_but": {}}
    for bug_id, title, edits in BUGS:
        answers, failed, _ = evaluate(apply_edits(golden, edits, bug_id), GOLDEN, [PACKAGE])
        report["single"][bug_id] = {
            "title": title,
            "probes": [k for k in truth if answers[k] != truth[k]],
            "failing_tests": failed,
        }
    # For each probe: with every bug planted except the ones it depends on
    # (as found above), the probe must already show its true value.
    for probe in truth:
        deps = [b for b, info in report["single"].items() if probe in info["probes"]]
        rest = golden
        for other, _, edits in BUGS:
            if other not in deps:
                rest = apply_edits(rest, edits, other)
        answers, _, _ = evaluate(rest, GOLDEN, [PACKAGE], with_tests=False)
        report["all_but"][probe] = {"depends_on": deps, "correct_when_only_these_fixed": answers[probe] == truth[probe]}
    return report


def main(argv):
    golden = read_tree(GOLDEN)
    truth, golden_failed, golden_total = evaluate(golden, GOLDEN, [PACKAGE])
    if golden_failed:
        raise SystemExit(f"golden tests fail: {golden_failed}")
    buggy = plant_all(golden)
    write_tree(DATA, buggy)
    on_disk = read_tree(DATA)
    if on_disk != buggy:
        raise SystemExit("data/ does not read back as written")
    answers, failed, total = evaluate(on_disk, DATA, [PACKAGE])
    unaffected = [k for k in truth if answers[k] == truth[k]]
    if unaffected:
        raise SystemExit(f"probes not affected by the planted bugs: {unaffected}")
    with open(os.path.join(HERE, "ground_truth.json"), "w", encoding="utf-8") as fh:
        json.dump(truth, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    lines = sum(t.count("\n") for p, t in on_disk.items() if p.endswith(".py"))
    print(f"golden: {golden_total} tests, all pass")
    print(f"data/: {len(on_disk)} files, {lines} python lines, {len(BUGS)} bugs planted")
    print(f"data/: {total} tests, {len(failed)} fail or error")
    for k in truth:
        print(f"  {k}: truth={truth[k]!r}")
        print(f"  {' ' * len(k)}  buggy={answers[k]!r}")
    if "--analyze" in argv:
        report = analyze(golden, truth, golden_failed)
        report["all_bugs_failing_tests"] = failed
        with open(os.path.join(HERE, "analysis.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
            fh.write("\n")
        for bug_id, info in report["single"].items():
            print(f"{bug_id} {info['title']}: probes={info['probes']} tests={len(info['failing_tests'])}")
        for probe, info in report["all_but"].items():
            print(f"{probe}: depends on {info['depends_on']}; fixing only those suffices: {info['correct_when_only_these_fixed']}")


if __name__ == "__main__":
    main(sys.argv[1:])
