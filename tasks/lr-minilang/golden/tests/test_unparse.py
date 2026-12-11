import unittest

from brook.driver import run_source
from brook.folder import fold
from brook.parser import parse
from brook.unparse import quote, unparse, unparse_expr


def canon(src):
    return unparse(parse(src))


def expr_text(src):
    return unparse_expr(parse(src + ";").body[0].expr)


class UnparseExpressionTests(unittest.TestCase):
    def test_minimal_parentheses(self):
        self.assertEqual(expr_text("(1 + 2) * 3"), "(1 + 2) * 3")
        self.assertEqual(expr_text("1 + (2 * 3)"), "1 + 2 * 3")

    def test_left_associative_needs_parens_on_right(self):
        self.assertEqual(expr_text("a - (b - c)"), "a - (b - c)")
        self.assertEqual(expr_text("(a - b) - c"), "a - b - c")

    def test_power_layout(self):
        self.assertEqual(expr_text("2 ** (3 ** 2)"), "2 ** 3 ** 2")
        self.assertEqual(expr_text("(2 ** 3) ** 2"), "(2 ** 3) ** 2")
        self.assertEqual(expr_text("(-x) ** 2"), "(-x) ** 2")
        self.assertEqual(expr_text("-(x ** 2)"), "-x ** 2")

    def test_logic(self):
        self.assertEqual(expr_text("not (a and b) or c"), "not (a and b) or c")
        self.assertEqual(expr_text("(a == b) == c"), "(a == b) == c")

    def test_postfix(self):
        self.assertEqual(expr_text("(f)(1)[2][1:]"), "f(1)[2][1:]")
        self.assertEqual(expr_text("(a + b)[0]"), "(a + b)[0]")

    def test_literals(self):
        self.assertEqual(expr_text('[nil, true, 1.5, "a\\"b", {1: [2]}]'), '[nil, true, 1.5, "a\\"b", {1: [2]}]')

    def test_quote_controls(self):
        self.assertEqual(quote("a\nb\x01\0"), '"a\\nb\\u{1}\\0"')

    def test_function_expression_on_one_line(self):
        self.assertEqual(expr_text("fn (x) { if x { return 1; } return 2; }"), "fn (x) { if x { return 1; } return 2; }")

    def test_folded_negative_base(self):
        program = parse("print((-2) ** 2);")
        fold(program)
        self.assertEqual(unparse(program), "print(4);\n")


class UnparseProgramTests(unittest.TestCase):
    SOURCE = """
fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); }
let xs = [];
for i in range(10) { if i % 3 == 0 { continue; } elif i > 7 { break; } else { push(xs, fib(i)); } }
let m = {"a": 1,};
m["a"] **= 3;
while false {}
{ let inner = m; }
print(xs, m);
"""

    def test_layout(self):
        text = canon("if a { b(); } elif c { } else { d = 1; }")
        self.assertEqual(text, "if a {\n    b();\n} elif c {} else {\n    d = 1;\n}\n")

    def test_idempotent(self):
        once = canon(self.SOURCE)
        self.assertEqual(canon(once), once)

    def test_same_behaviour(self):
        self.assertEqual(run_source(canon(self.SOURCE)), run_source(self.SOURCE))

    def test_map_statement_wrapped(self):
        self.assertEqual(canon('({"k": 1});'), '({"k": 1});\n')

    def test_empty(self):
        self.assertEqual(canon("# nothing\n"), "")
