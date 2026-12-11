"""Generate data/ for lr-minilang (the brook language: compiler and stack VM).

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
PACKAGE = "brook"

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
        "L1",
        "\\u{...} escapes read as decimal instead of hexadecimal (2)",
        [("brook/lexer.py", "            code = int(digits, 16)\n", "            code = int(digits)\n")],
    ),
    (
        "P1",
        "the right operand of ** cannot start with unary minus (3.2)",
        [("brook/parser.py", '            return Binary(line, "**", base, self.unary())\n', '            return Binary(line, "**", base, self.power())\n')],
    ),
    (
        "R1",
        "assigning to a function or builtin name passes the resolver (4)",
        [("brook/resolver.py", "        if kind != VAR:\n", "        if kind == CONST:\n")],
    ),
    (
        "F1",
        "the folder's integer // truncates toward zero instead of flooring (5.2, 6)",
        [("brook/folder.py", '    "//": lambda a, b: a // b,\n', '    "//": lambda a, b: int(a / b),\n')],
    ),
    (
        "C1",
        "continue in a for loop closes the iteration scope twice (7.2)",
        [("brook/compiler.py", "        loop = Loop(self.scope_depth, self.scope_depth + 1)\n", "        loop = Loop(self.scope_depth, self.scope_depth)\n")],
    ),
    (
        "C2",
        "t[i] op= v evaluates t and i twice (7.1)",
        [(
            "brook/compiler.py",
            "            self.emit(op.DUP2, None, node.line)\n            self.emit(op.INDEX, None, node.line)\n",
            "            self.expr(node.target)\n            self.expr(node.index)\n            self.emit(op.INDEX, None, node.line)\n",
        )],
    ),
    (
        "K1",
        "the constant pool merges equal-comparing constants of different types (1, 1.0, true) (7.1)",
        [("brook/opcodes.py", "        key = (type(value).__name__, repr(value))\n", "        key = value\n")],
    ),
    (
        "V1",
        "BUILD_LIST of zero items takes the whole stack (stack[-0:]) (7)",
        [(
            "brook/vm.py",
            "            items = stack[len(stack) - n:]\n            del stack[len(stack) - n:]\n",
            "            items = stack[-n:]\n            del stack[-n:]\n",
        )],
    ),
    (
        "M1",
        "one call frame more than max_depth is allowed (7.3)",
        [("brook/vm.py", "        if len(frames) >= self.max_depth:\n", "        if len(frames) > self.max_depth:\n")],
    ),
    (
        "E1",
        "map equality depends on key order (5.3)",
        [(
            "brook/values.py",
            "        return len(a) == len(b) and all(k in b and equals(a[k], b[k]) for k in a)\n",
            "        return list(a) == list(b) and all(equals(a[k], b[k]) for k in a)\n",
        )],
    ),
    (
        "S1",
        "for over a list iterates the live list, not a snapshot (7.2)",
        [("brook/sequences.py", "    if isinstance(value, list):\n        return iter(list(value))\n", "    if isinstance(value, list):\n        return iter(value)\n")],
    ),
    (
        "T1",
        "floats print with 15 significant digits instead of the shortest round-trip form (5.5)",
        [(
            "brook/values.py",
            "    return repr(x)\n",
            '    text = f"{x:.15g}"\n    if "." not in text and "e" not in text:\n        text += ".0"\n    return text\n',
        )],
    ),
    (
        "FM2",
        "format's .Nf rounds the binary value of a float, not the digits str() shows (8.1)",
        [(
            "brook/fmt.py",
            "    if isinstance(value, float):\n        d = Decimal(repr(value))\n    else:\n        d = Decimal(value)\n",
            "    d = Decimal(value)\n",
        )],
    ),
    (
        "B1",
        "round() rounds halves to even, and a test was changed to match (8)",
        [
            ("brook/builtins.py", "from decimal import ROUND_HALF_UP, Decimal\n", "from decimal import ROUND_HALF_EVEN, Decimal\n"),
            ("brook/builtins.py", "    q = d.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)\n", "    q = d.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_EVEN)\n"),
            (
                "tests/test_builtins.py",
                '    def test_round(self):\n        self.assertEqual(run("print(round(2.5), round(-2.5), round(1.005, 2));"), "3 -3 1.01")\n',
                '    def test_round_halves_to_even(self):\n        self.assertEqual(run("print(round(2.5), round(-2.5), round(1.005, 2));"), "2 -2 1.0")\n',
            ),
        ],
    ),
    (
        "B2",
        "split() without a separator splits at single spaces (8)",
        [(
            "brook/builtins.py",
            'def b_split(s, sep=None):\n    if sep is None:\n        _need(isinstance(s, str), "split() needs a string")\n        return s.split()\n    _need(',
            'def b_split(s, sep=" "):\n    _need(',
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
