import unittest

from brook.driver import compile_source
from brook.folder import fold
from brook.nodes import Binary, Literal
from brook.parser import parse

from .support import run


def folded(src):
    program, count = fold(parse(src + ";"))
    return program.body[0].expr, count


class FolderTests(unittest.TestCase):
    def test_arithmetic(self):
        node, count = folded("1 + 2 * 3")
        self.assertEqual((node.value, count), (7, 2))

    def test_strings(self):
        self.assertEqual(folded('"ab" + "cd"')[0].value, "abcd")

    def test_repeat(self):
        self.assertEqual(folded('"ab" * 3')[0].value, "ababab")

    def test_floor_div_positive(self):
        self.assertEqual(folded("17 // 5")[0].value, 3)

    def test_mod_positive(self):
        self.assertEqual(folded("17 % 5")[0].value, 2)

    def test_division_by_zero_left_alone(self):
        self.assertIsInstance(folded("1 // 0")[0], Binary)

    def test_type_error_left_alone(self):
        self.assertIsInstance(folded('"a" - 1')[0], Binary)

    def test_comparison(self):
        self.assertIs(folded("3 < 4")[0].value, True)

    def test_logical_literal_left(self):
        node, _ = folded("0 or x")
        self.assertEqual(node.name, "x")
        node, _ = folded("2 or x")
        self.assertIsInstance(node, Literal)

    def test_not(self):
        self.assertIs(folded("not 0")[0].value, True)

    def test_lists_not_folded(self):
        self.assertIsInstance(folded("[1] + [2]")[0], Binary)

    def test_runtime_error_keeps_line(self):
        self.assertEqual(run("let a = 1;\nprint(a);\nprint(1 // 0);"), "1 | error: division by zero (line 3)")

    def test_optimize_flag(self):
        self.assertEqual(run("print(2 * 21);", optimize=False), "42")
        self.assertEqual(len(compile_source("print(2 * 21);").constants), 1)
