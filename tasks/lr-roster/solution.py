"""Reference solution for lr-roster.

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
PACKAGE = "shiftwise"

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
    # 5.1: the night that began the evening before the shift's date counts too.
    ("shiftwise/clock.py", "    day = start.date()\n", "    day = start.date() - timedelta(days=1)\n"),
    # 5: breaks start strictly above 6 h and 10 h; the test that said otherwise is wrong.
    ("shiftwise/breaks.py", "        if scheduled_minutes >= threshold:\n", "        if scheduled_minutes > threshold:\n"),
    (
        "tests/test_availability_breaks.py",
        "    def test_six_hours_takes_the_short_break(self):\n        self.assertEqual(unpaid_break(360), 30)\n",
        "    def test_six_hours_exactly_has_no_break(self):\n        self.assertEqual(unpaid_break(360), 0)\n",
    ),
    # 6.4: exactly 11 hours of rest is enough.
    ("shiftwise/rules/rest.py", "            if gap <= MIN_REST:\n", "            if gap < MIN_REST:\n"),
    # 6.5: the run counts the shift's own date.
    ("shiftwise/rules/consecutive.py", "    n = 0\n    x = d - ONE_DAY\n", "    n = 1\n    x = d - ONE_DAY\n"),
    # 7.2: most senior first.
    ("shiftwise/solver/ranking.py", "week_key(shift.date)), emp.seniority, emp.id)", "week_key(shift.date)), -emp.seniority, emp.id)"),
    # 7.1: pay weeks are keyed by ISO year.
    ("shiftwise/weeks.py", "    return (d.year, iso.week)\n", "    return (iso.year, iso.week)\n"),
    # 3: last weekday of a month.
    ("shiftwise/holidays.py", "        offset = (weekday - last.weekday()) % 7\n", "        offset = (last.weekday() - weekday) % 7\n"),
    # 3: the holidays observed in a range, wherever the date they move from falls.
    ("shiftwise/holidays.py", "        for year in range(start.year, end.year + 1):\n",
     "        for year in range(start.year - 1, end.year + 2):\n"),
    # 3: Saturday holidays are observed on the Friday before.
    ("shiftwise/holidays.py", "    if d.weekday() == 5:\n        return d + timedelta(days=2)\n", "    if d.weekday() == 5:\n        return d - timedelta(days=1)\n"),
    # 9.2: one premium per minute; night only on non-holiday, non-Sunday parts.
    ("shiftwise/pay/premiums.py", "            sunday += minutes\n        night += night_overlap_minutes(seg0, seg1)\n",
     "            sunday += minutes\n        else:\n            night += night_overlap_minutes(seg0, seg1)\n"),
    # 9.3: daily overtime is measured on paid minutes.
    ("shiftwise/pay/payslip.py", "    daily = daily_overtime_minutes(scheduled)\n", "    daily = daily_overtime_minutes(paid)\n"),
    # 9.3: weekly overtime excludes minutes already paid as daily overtime.
    ("shiftwise/pay/overtime.py", "    return max(0, sum(paid) - WEEKLY_LIMIT_MINUTES)\n", "    return max(0, sum(paid) - WEEKLY_LIMIT_MINUTES - sum(daily))\n"),
    # 6.7: the age goes up on the birthday itself.
    ("shiftwise/ages.py", "    if (d.month, d.day) <= (birth.month, birth.day):\n", "    if (d.month, d.day) < (birth.month, birth.day):\n"),
    # 4: overnight windows of the previous weekday can cover a shift.
    (
        "shiftwise/availability.py",
        "    return concrete_windows(emp, day)\n",
        "    return concrete_windows(emp, day - timedelta(days=1)) + concrete_windows(emp, day)\n",
    ),
    # 2.1: no availability key means always available.
    ("shiftwise/loader.py", "    avail_raw = raw[\"availability\"]\n", "    avail_raw = raw.get(\"availability\")\n"),
]


def main():
    fixed = apply_edits(read_tree(DATA), FIXES, "fix")
    answers, failed, total = evaluate(fixed, DATA, [PACKAGE])
    if failed:
        raise SystemExit(f"repaired package still fails {len(failed)} of {total} tests: {failed}")
    print(json.dumps(answers, ensure_ascii=False, sort_keys=False))


if __name__ == "__main__":
    main()
