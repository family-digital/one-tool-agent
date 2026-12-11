"""Reference solution for lr-mrp.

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
PACKAGE = "plantwise"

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

# (file, defective text, repaired text) -- one per defect, SPEC section in the title.
FIXES = [
    # U1: converting a unit to itself fails (3)
    ('plantwise/units.py', '    """How many ``to_unit`` one ``from_unit`` is."""\n    try:\n', '    """How many ``to_unit`` one ``from_unit`` is."""\n    if from_unit == to_unit:\n        return Decimal(1)\n    try:\n'),
    # C1: lead-time offset counts holidays as working days (2)
    ('plantwise/calendar.py', '            d -= timedelta(days=1)\n            if d.weekday() in self.workdays:\n', '            d -= timedelta(days=1)\n            if self.is_working(d):\n'),
    # B1: a bill line still applies on its valid_to date (5)
    ('plantwise/bom.py', '        if self.valid_to is not None and on > self.valid_to:\n', '        if self.valid_to is not None and on >= self.valid_to:\n'),
    # L1: low-level code taken from the shallowest use, not the deepest (6)
    ('plantwise/lowlevel.py', '        value = min(code(p) + 1 for p in parents) if parents else 0\n', '        value = max(code(p) + 1 for p in parents) if parents else 0\n'),
    # D1: the demand time fence covers one bucket too many (8)
    ('plantwise/demand.py', '    return [od[t] if t <= fence else max(fc[t], od[t]) for t in range(horizon.weeks)]\n', '    return [od[t] if t < fence else max(fc[t], od[t]) for t in range(horizon.weeks)]\n'),
    # N1: an order is planned when stock only reaches safety stock (10)
    ('plantwise/netting.py', '        if available <= item.safety_stock:\n', '        if available < item.safety_stock:\n'),
    # N2: a lot expiring on a bucket's first day is still used in that bucket (7)
    ('plantwise/inventory.py', '        gone = sum(entry[2] for entry in self.dated if entry[0] < first_day)\n        self.dated = [entry for entry in self.dated if entry[0] >= first_day]\n', '        gone = sum(entry[2] for entry in self.dated if entry[0] <= first_day)\n        self.dated = [entry for entry in self.dated if entry[0] > first_day]\n'),
    # Z1: order multiple applied before the minimum (11)
    ('plantwise/lotsizing.py', '    if item.multiple > 1:\n        qty = ceil_div(qty, item.multiple) * item.multiple\n    qty = max(qty, item.min_qty)\n    return qty\n', '    qty = max(qty, item.min_qty)\n    if item.multiple > 1:\n        qty = ceil_div(qty, item.multiple) * item.multiple\n    return qty\n'),
    # Z2: EOQ rounded half-up instead of up (11)
    ('plantwise/lotsizing.py', 'from decimal import ROUND_HALF_UP, Decimal\n', 'from decimal import ROUND_CEILING, Decimal\n'),
    ('plantwise/lotsizing.py', '    return int(value.to_integral_value(rounding=ROUND_HALF_UP))\n', '    return int(value.to_integral_value(rounding=ROUND_CEILING))\n'),
    # Z3: POQ covers one period too many (11)
    ('plantwise/lotsizing.py', '        window = shortfalls[: item.poq_periods + 1]\n', '        window = shortfalls[: item.poq_periods]\n'),
    # F1: FOQ orders one fixed quantity or the need, not whole multiples of foq (11)
    ('plantwise/lotsizing.py', '        return max(item.foq, need)\n', '        return item.foq * ceil_div(need, item.foq)\n'),
    # S1: component quantities rounded half-up instead of up (5)
    ('plantwise/explode.py', 'from decimal import ROUND_HALF_UP, Decimal\n', 'from decimal import ROUND_CEILING, Decimal\n'),
    ('plantwise/explode.py', '    return int(exact.to_integral_value(rounding=ROUND_HALF_UP))\n', '    return int(exact.to_integral_value(rounding=ROUND_CEILING))\n'),
    # K1: overhead charged on material plus labour (14)
    ('plantwise/costing.py', '            overhead = (material + labour) * item.overhead_rate\n', '            overhead = labour * item.overhead_rate\n'),
    # K2: cost roll-up ignores the bill line's unit (14)
    ('plantwise/costing.py', '                per = line.qty * (100 + line.scrap_pct) / 100\n', '                per = per_parent_unit(line, comp.unit) * (100 + line.scrap_pct) / 100\n'),
    # A1: ABC classes from the share including the item itself, and a test changed to match (15)
    ('plantwise/abc.py', '        share = (before + value) / total if total else Decimal(0)\n        if share <= a_share:\n            out[item_id] = "A"\n        elif share <= b_share:\n', '        share = before / total if total else Decimal(0)\n        if share < a_share:\n            out[item_id] = "A"\n        elif share < b_share:\n'),
    ('tests/test_costing.py', '    def test_item_crossing_the_line_drops_a_class(self):\n        values = {"X": Decimal(700), "Y": Decimal(200), "Z": Decimal(100)}\n        self.assertEqual(classify(values), {"X": "A", "Y": "B", "Z": "C"})\n', '    def test_item_crossing_the_line(self):\n        values = {"X": Decimal(700), "Y": Decimal(200), "Z": Decimal(100)}\n        self.assertEqual(classify(values), {"X": "A", "Y": "A", "Z": "B"})\n'),
]


def main():
    fixed = apply_edits(read_tree(DATA), FIXES, "fix")
    answers, failed, total = evaluate(fixed, DATA, [PACKAGE])
    if failed:
        raise SystemExit(f"repaired package still fails {len(failed)} of {total} tests: {failed}")
    print(json.dumps(answers, ensure_ascii=False, sort_keys=False))


if __name__ == "__main__":
    main()
