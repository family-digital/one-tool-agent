"""Reference solution for lr-minilang.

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

# (file, defective text, repaired text) -- one per defect, SPEC section in the note.
FIXES = [
    # 2: \u{X} is hexadecimal
    ("brook/lexer.py", "            code = int(digits)\n", "            code = int(digits, 16)\n"),
    # 3.2: the exponent is a unary-level expression
    ("brook/parser.py", '            return Binary(line, "**", base, self.power())\n', '            return Binary(line, "**", base, self.unary())\n'),
    # 4: only variables can be assigned
    ("brook/resolver.py", "        if kind == CONST:\n", "        if kind != VAR:\n"),
    # 5.2 / 6: folding floors like the VM
    ("brook/folder.py", '    "//": lambda a, b: int(a / b),\n', '    "//": lambda a, b: a // b,\n'),
    # 7.2: continue in a for loop keeps the iteration scope for the loop's own POP_SCOPE
    (
        "brook/compiler.py",
        "        next_jump = self.emit(op.ITER_NEXT, None, node.line)\n        loop = Loop(self.scope_depth, self.scope_depth)\n",
        "        next_jump = self.emit(op.ITER_NEXT, None, node.line)\n        loop = Loop(self.scope_depth, self.scope_depth + 1)\n",
    ),
    # 7.1: t and i evaluated once in t[i] op= v
    (
        "brook/compiler.py",
        "            self.expr(node.target)\n            self.expr(node.index)\n            self.emit(op.INDEX, None, node.line)\n",
        "            self.emit(op.DUP2, None, node.line)\n            self.emit(op.INDEX, None, node.line)\n",
    ),
    # 7.1: constants keep their type
    ("brook/opcodes.py", "        key = value\n", "        key = (type(value).__name__, repr(value))\n"),
    # 7: an empty list literal takes nothing from the stack
    (
        "brook/vm.py",
        "            items = stack[-n:]\n            del stack[-n:]\n",
        "            items = stack[len(stack) - n:]\n            del stack[len(stack) - n:]\n",
    ),
    # 7.3: at most max_depth frames
    ("brook/vm.py", "        if len(frames) > self.max_depth:\n", "        if len(frames) >= self.max_depth:\n"),
    # 5.3: map equality ignores key order
    (
        "brook/values.py",
        "        return list(a) == list(b) and all(equals(a[k], b[k]) for k in a)\n",
        "        return len(a) == len(b) and all(k in b and equals(a[k], b[k]) for k in a)\n",
    ),
    # 7.2: a for loop iterates a snapshot of the list
    ("brook/sequences.py", "    if isinstance(value, list):\n        return iter(value)\n", "    if isinstance(value, list):\n        return iter(list(value))\n"),
    # 5.5: floats print as the shortest round-trip text
    (
        "brook/values.py",
        '    text = f"{x:.15g}"\n    if "." not in text and "e" not in text:\n        text += ".0"\n    return text\n',
        "    return repr(x)\n",
    ),
    # 8.1: .Nf rounds the digits str() shows
    (
        "brook/fmt.py",
        "    d = Decimal(value)\n    q = d.quantize",
        "    d = Decimal(repr(value)) if isinstance(value, float) else Decimal(value)\n    q = d.quantize",
    ),
    # 8: round() rounds halves away from zero; the test that asserted half-even is wrong
    ("brook/builtins.py", "from decimal import ROUND_HALF_EVEN, Decimal\n", "from decimal import ROUND_HALF_UP, Decimal\n"),
    ("brook/builtins.py", "rounding=ROUND_HALF_EVEN)\n", "rounding=ROUND_HALF_UP)\n"),
    (
        "tests/test_builtins.py",
        '    def test_round_halves_to_even(self):\n        self.assertEqual(run("print(round(2.5), round(-2.5), round(1.005, 2));"), "2 -2 1.0")\n',
        '    def test_round(self):\n        self.assertEqual(run("print(round(2.5), round(-2.5), round(1.005, 2));"), "3 -3 1.01")\n',
    ),
    # 8: split() without a separator splits at runs of whitespace
    (
        "brook/builtins.py",
        'def b_split(s, sep=" "):\n    _need(',
        'def b_split(s, sep=None):\n    if sep is None:\n        _need(isinstance(s, str), "split() needs a string")\n        return s.split()\n    _need(',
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
