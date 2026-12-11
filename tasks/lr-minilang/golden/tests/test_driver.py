import unittest

from brook.disasm import constants, count_ops, disassemble
from brook.driver import compile_source, run_source


class DriverTests(unittest.TestCase):
    def test_run_source_lines(self):
        self.assertEqual(run_source('print("a"); print("b", 1);'), ["a", "b 1"])

    def test_parse_error_reported(self):
        self.assertEqual(run_source("let = 3;"), ["error: expected a name after 'let', found '=' (line 1)"])

    def test_compile_error_reported(self):
        self.assertEqual(run_source("x = 1;"), ["error: undefined variable 'x' (line 1)"])

    def test_output_before_error_kept(self):
        self.assertEqual(run_source('print(1);\nprint(nil + 1);'), ["1", "error: cannot add nil and int (line 2)"])

    def test_disassemble(self):
        lines = disassemble(compile_source("let a = 1 + 2; print(a);"))
        self.assertEqual(lines[0], "== <program> ==")
        self.assertEqual(lines[1], "0000 CONST              0 (3)")
        self.assertEqual(lines[2], "0001 DECLARE            a")

    def test_constants_include_nested(self):
        code = compile_source('fn f() { return "x" * 2; } print(f());')
        self.assertIn('"xx"', constants(code))

    def test_count_ops(self):
        counts = count_ops(compile_source("for i in [1, 2] { print(i); }"))
        self.assertEqual((counts["ITER_INIT"], counts["PUSH_SCOPE"], counts["POP_SCOPE"]), (1, 1, 1))
