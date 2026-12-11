import unittest

from brook.builtins import BUILTIN_NAMES
from brook.errors import CompileError
from brook.parser import parse
from brook.resolver import resolve


def check(src):
    return resolve(parse(src), BUILTIN_NAMES)


class ResolverTests(unittest.TestCase):
    def test_ok(self):
        check("let a = 1; a = a + 1; print(a);")

    def test_undefined(self):
        with self.assertRaises(CompileError) as ctx:
            check("print(b);")
        self.assertIn("undefined variable 'b'", ctx.exception.message)

    def test_use_before_declaration(self):
        with self.assertRaises(CompileError):
            check("print(a); let a = 1;")

    def test_duplicate(self):
        with self.assertRaises(CompileError):
            check("let a = 1; let a = 2;")

    def test_shadowing_in_block(self):
        check("let a = 1; { let a = 2; }")

    def test_const(self):
        with self.assertRaises(CompileError) as ctx:
            check("const k = 1; k = 2;")
        self.assertIn("constant", ctx.exception.message)

    def test_const_compound(self):
        with self.assertRaises(CompileError):
            check("const k = 1; k += 2;")

    def test_function_name_is_not_assignable(self):
        with self.assertRaises(CompileError):
            check("fn f() { } f = 1;")

    def test_builtin_not_assignable(self):
        with self.assertRaises(CompileError):
            check("print = 1;")

    def test_builtin_may_be_shadowed(self):
        check("let len = 3; print(len);")

    def test_hoisting(self):
        check("fn a() { return b(); } fn b() { return 1; }")

    def test_break_outside_loop(self):
        with self.assertRaises(CompileError):
            check("break;")

    def test_break_inside_function_inside_loop(self):
        with self.assertRaises(CompileError):
            check("while true { fn f() { break; } }")

    def test_return_outside_function(self):
        with self.assertRaises(CompileError):
            check("return 1;")

    def test_loop_variable_scoped(self):
        with self.assertRaises(CompileError):
            check("for i in [1] { } print(i);")
