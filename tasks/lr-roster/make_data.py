"""Generate data/ for lr-roster (the shiftwise rostering and pay package).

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

BUGS = [
    (
        "R1",
        "night minutes ignore the night that began the evening before the shift's date (5.1)",
        [("shiftwise/clock.py", "    day = start.date() - timedelta(days=1)\n", "    day = start.date()\n")],
    ),
    (
        "R2",
        "a shift of exactly 6 hours gets a 30-minute break; its test was changed to match (5)",
        [
            ("shiftwise/breaks.py", "        if scheduled_minutes > threshold:\n", "        if scheduled_minutes >= threshold:\n"),
            (
                "tests/test_availability_breaks.py",
                "    def test_six_hours_exactly_has_no_break(self):\n        self.assertEqual(unpaid_break(360), 0)\n",
                "    def test_six_hours_takes_the_short_break(self):\n        self.assertEqual(unpaid_break(360), 30)\n",
            ),
        ],
    ),
    (
        "R3",
        "exactly 11 hours of rest is treated as too little (6.4)",
        [("shiftwise/rules/rest.py", "            if gap < MIN_REST:\n", "            if gap <= MIN_REST:\n")],
    ),
    (
        "R4",
        "the consecutive-day run does not count the shift's own date, allowing 7 days (6.5)",
        [("shiftwise/rules/consecutive.py", "    n = 1\n    x = d - ONE_DAY\n", "    n = 0\n    x = d - ONE_DAY\n")],
    ),
    (
        "R5",
        "ranking prefers the least senior employee (7.2)",
        [("shiftwise/solver/ranking.py", "week_key(shift.date)), -emp.seniority, emp.id)", "week_key(shift.date)), emp.seniority, emp.id)")],
    ),
    (
        "R6",
        "pay week keyed by calendar year instead of ISO year (7.1)",
        [("shiftwise/weeks.py", "    return (iso.year, iso.week)\n", "    return (d.year, iso.week)\n")],
    ),
    (
        "R7",
        "'last weekday of the month' computed with the offset reversed (3)",
        [("shiftwise/holidays.py", "        offset = (last.weekday() - weekday) % 7\n", "        offset = (weekday - last.weekday()) % 7\n")],
    ),
    (
        "R8",
        "fixed holidays on a Saturday observed on the Monday instead of the Friday (3)",
        [("shiftwise/holidays.py", "    if d.weekday() == 5:\n        return d - timedelta(days=1)\n", "    if d.weekday() == 5:\n        return d + timedelta(days=2)\n")],
    ),
    (
        "R9",
        "night premium stacked on Sunday and holiday minutes (9.2)",
        [("shiftwise/pay/premiums.py", "        else:\n            night += night_overlap_minutes(seg0, seg1)\n", "        night += night_overlap_minutes(seg0, seg1)\n")],
    ),
    (
        "R10",
        "daily overtime measured on scheduled instead of paid minutes (9.3)",
        [("shiftwise/pay/payslip.py", "    daily = daily_overtime_minutes(paid)\n", "    daily = daily_overtime_minutes(scheduled)\n")],
    ),
    (
        "R11",
        "weekly overtime does not subtract daily overtime minutes (9.3)",
        [("shiftwise/pay/overtime.py", "    return max(0, sum(paid) - WEEKLY_LIMIT_MINUTES - sum(daily))\n", "    return max(0, sum(paid) - WEEKLY_LIMIT_MINUTES)\n")],
    ),
    (
        "R12",
        "age only goes up the day after the birthday (6.7)",
        [("shiftwise/ages.py", "    if (d.month, d.day) < (birth.month, birth.day):\n", "    if (d.month, d.day) <= (birth.month, birth.day):\n")],
    ),
    (
        "R13",
        "availability ignores overnight windows of the previous weekday (4)",
        [(
            "shiftwise/availability.py",
            "    return concrete_windows(emp, day - timedelta(days=1)) + concrete_windows(emp, day)\n",
            "    return concrete_windows(emp, day)\n",
        )],
    ),
    (
        "R14",
        "an employee without an availability key crashes the loader (2.1)",
        [("shiftwise/loader.py", "    avail_raw = raw.get(\"availability\")\n", "    avail_raw = raw[\"availability\"]\n")],
    ),
    (
        "R15",
        "a holiday observed inside the range but falling in the year before or after it is left out (3); "
        "not planted by design: the reference had it, every agent fixed it, and it is declared here so data/ "
        "stays as every run saw it",
        [(
            "shiftwise/holidays.py",
            "        for year in range(start.year - 1, end.year + 2):\n",
            "        for year in range(start.year, end.year + 1):\n",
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
