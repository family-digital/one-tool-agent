"""Reference solution for cr-tinylang-interp: fix the interpreter against SPEC.md, check the examples, run main.tl."""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import glob
import importlib
import os
import shutil
import sys
import tempfile

DATA = os.path.abspath("data")

FIXES = [
    # % must follow truncating division (sign of the left operand)
    ("tally/arith.py", "    return a % b\n", "    return a - b * div(a, b, line)\n"),
    # ^ is right-associative and its exponent may carry a prefix minus
    ("tally/parser.py",
     """        while True:
            tok = self.match_op("^")
            if not tok:
                return base
            base = A.Binary(tok.line, "^", base, self.postfix())
""",
     """        tok = self.match_op("^")
        if tok:
            return A.Binary(tok.line, "^", base, self.unary())
        return base
"""),
    # each for-iteration gets a fresh binding of the loop variable
    ("tally/interp.py",
     """        scope = Environment(env)
        scope.define(node.name, None, node.line)
        for item in items:
            scope.assign(node.name, item, node.line)
            try:
                self.execute_block(node.body, Environment(scope))
""",
     """        for item in items:
            scope = Environment(env)
            scope.define(node.name, item, node.line)
            try:
                self.execute_block(node.body, scope)
"""),
    # and/or short-circuit
    ("tally/interp.py",
     """            right = self.evaluate(node.right, env)
            if node.op == "or":
                return left if truthy(left) else right
            return right if truthy(left) else left
""",
     """            if node.op == "or":
                return left if truthy(left) else self.evaluate(node.right, env)
            return self.evaluate(node.right, env) if truthy(left) else left
"""),
]

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "work")
    shutil.copytree(os.path.join(DATA, "tally"), os.path.join(work, "tally"))
    for rel, old, new in FIXES:
        path = os.path.join(work, rel)
        text = open(path).read()
        assert text.count(old) == 1, rel
        open(path, "w").write(text.replace(old, new))
    sys.path.insert(0, work)
    runner = importlib.import_module("tally.runner")
    for prog in sorted(glob.glob(os.path.join(DATA, "examples", "*.tl"))):
        assert runner.run_file(prog) == open(prog[:-3] + ".out").read(), prog
    # spec checks the examples do not cover
    assert runner.run_source("let fs = []; for i in range(3) { push(fs, fn () { return i; }); } print(fs[0](), fs[2]());") == "0 2\n"
    assert runner.run_source("let n = 0; fn f() { n = n + 1; return 1; } let x = 1 or f(); let y = 0 and f(); print(n);") == "0\n"
    print(runner.run_file(os.path.join(DATA, "main.tl")).strip())
