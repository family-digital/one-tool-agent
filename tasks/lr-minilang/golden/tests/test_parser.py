import unittest

from brook.errors import ParseError
from brook.nodes import Assign, Binary, Call, Compare, FnDecl, If, IndexAssign, Logical, MapLit, Slice, Unary
from brook.parser import parse


def expr(src):
    return parse(src + ";").body[0].expr


class PrecedenceTests(unittest.TestCase):
    def test_mul_over_add(self):
        e = expr("1 + 2 * 3")
        self.assertEqual((e.op, e.right.op), ("+", "*"))

    def test_left_assoc_sub(self):
        e = expr("a - b - c")
        self.assertEqual((e.op, e.left.op), ("-", "-"))

    def test_modulo_binds_like_multiplication(self):
        e = expr("a - b % c")
        self.assertEqual((e.op, e.right.op), ("-", "%"))

    def test_unary_minus_looser_than_power(self):
        e = expr("-x ** 2")
        self.assertIsInstance(e, Unary)
        self.assertEqual(e.operand.op, "**")

    def test_power_exponent_may_be_negative(self):
        e = expr("x ** -1")
        self.assertIsInstance(e.right, Unary)

    def test_not_looser_than_comparison(self):
        e = expr("not a == b")
        self.assertIsInstance(e.operand, Compare)

    def test_and_or(self):
        e = expr("a or b and c")
        self.assertIsInstance(e, Logical)
        self.assertEqual((e.op, e.right.op), ("or", "and"))

    def test_no_chained_comparison(self):
        with self.assertRaises(ParseError):
            parse("a < b < c;")


class PostfixTests(unittest.TestCase):
    def test_call_and_index(self):
        e = expr("f(1, 2)[0]")
        self.assertIsInstance(e.target, Call)
        self.assertEqual(len(e.target.args), 2)

    def test_slice(self):
        e = expr("s[1:]")
        self.assertIsInstance(e, Slice)
        self.assertIsNone(e.stop)

    def test_empty_index(self):
        with self.assertRaises(ParseError):
            parse("s[];")

    def test_trailing_commas(self):
        self.assertEqual(len(expr("[1, 2,]").items), 2)
        self.assertIsInstance(expr('({"a": 1,})'), MapLit)


class StatementTests(unittest.TestCase):
    def test_compound_assignment(self):
        s = parse("x += 2;").body[0]
        self.assertIsInstance(s, Assign)
        self.assertEqual(s.op, "+")

    def test_index_assignment(self):
        self.assertIsInstance(parse("m[k] //= 2;").body[0], IndexAssign)

    def test_bad_target(self):
        with self.assertRaises(ParseError):
            parse("f() = 3;")

    def test_if_elif_else(self):
        s = parse("if a { } elif b { } else { }").body[0]
        self.assertIsInstance(s, If)
        self.assertEqual(len(s.branches), 2)
        self.assertEqual(s.else_body, [])

    def test_fn_decl(self):
        s = parse("fn add(a, b) { return a + b; }").body[0]
        self.assertIsInstance(s, FnDecl)
        self.assertEqual(s.params, ["a", "b"])

    def test_duplicate_param(self):
        with self.assertRaises(ParseError):
            parse("fn f(a, a) { }")

    def test_missing_semicolon(self):
        with self.assertRaises(ParseError) as ctx:
            parse("let a = 1\nlet b = 2;")
        self.assertEqual(ctx.exception.line, 2)

    def test_unclosed_block(self):
        with self.assertRaises(ParseError):
            parse("while x { print(1);")
