import unittest

from .support import run


class BuiltinTests(unittest.TestCase):
    def test_len_str_type(self):
        self.assertEqual(run('print(len("abc"), len([1, 2]), str(1.5), type([]), type(nil));'), "3 2 1.5 list nil")

    def test_int_truncates(self):
        self.assertEqual(run('print(int(3.9), int(-3.9), int(" 42 "));'), "3 -3 42")

    def test_int_errors(self):
        self.assertEqual(run('print(int("4.5"));'), 'error: invalid integer: "4.5" (line 1)')

    def test_float(self):
        self.assertEqual(run('print(float("2.5"), float(3));'), "2.5 3.0")

    def test_range(self):
        self.assertEqual(run("print(range(3), range(5, 1, -2));"), "[0, 1, 2] [5, 3]")

    def test_range_zero_step(self):
        self.assertEqual(run("range(1, 2, 0);"), "error: range() step must not be zero (line 1)")

    def test_push_pop(self):
        self.assertEqual(run("let a = [1]; push(a, 2); print(pop(a), a);"), "2 [1]")

    def test_pop_empty(self):
        self.assertEqual(run("pop([]);"), "error: pop() from an empty list (line 1)")

    def test_keys_in_insertion_order(self):
        self.assertEqual(run('print(keys({"b": 1, "a": 2}));'), '["b", "a"]')

    def test_values(self):
        self.assertEqual(run('print(values({"b": 1, "a": 2}));'), "[1, 2]")

    def test_join_split(self):
        self.assertEqual(run('print(join([1, "a", nil], "-"), split("a b c"));'), '1-a-nil ["a", "b", "c"]')

    def test_case(self):
        self.assertEqual(run('print(upper("aB"), lower("aB"));'), "AB ab")

    def test_min_max_sum(self):
        self.assertEqual(run("print(min(3, 1, 2), max([4, 9, 2]), sum([1, 2.5]));"), "1 9 3.5")

    def test_min_mixed(self):
        self.assertEqual(run('print(min(1, "a"));'), "error: min() needs all numbers or all strings (line 1)")

    def test_sorted(self):
        self.assertEqual(run('print(sorted([3, 1.5, 2]), sorted(["b", "a"]));'), '[1.5, 2, 3] ["a", "b"]')

    def test_reversed(self):
        self.assertEqual(run('print(reversed([1, 2]), reversed("ab"));'), "[2, 1] ba")

    def test_contains(self):
        self.assertEqual(run('print(contains([1, 2], 2.0), contains({"a": 1}, "b"), contains("hello", "ell"));'), "true false true")

    def test_round(self):
        self.assertEqual(run("print(round(2.5), round(-2.5), round(1.005, 2));"), "3 -3 1.01")

    def test_chr_ord(self):
        self.assertEqual(run('print(chr(97), ord("a"));'), "a 97")

    def test_builtin_arity(self):
        self.assertEqual(run("len();"), "error: len() got 0 argument(s) (line 1)")

    def test_format_basic(self):
        self.assertEqual(run('print(format("{} + {} = {}", 1, 2, 3));'), "1 + 2 = 3")

    def test_format_width(self):
        self.assertEqual(run('print(format("[{:>4}][{:<4}][{:^5}][{:05}]", 7, "ab", "c", -42));'), "[   7][ab  ][  c  ][-0042]")

    def test_format_braces(self):
        self.assertEqual(run('print(format("{{{}}}", 5));'), "{5}")

    def test_format_errors(self):
        self.assertEqual(run('format("{} {}", 1);'), "error: not enough arguments for format string (line 1)")
        self.assertEqual(run('format("{:x}", 1);'), "error: bad format spec '{:x}' (line 1)")

    def test_format_fixed(self):
        self.assertEqual(run('print(format("{:.2f} {:.1f}", 3.14159, 2));'), "3.14 2.0")
