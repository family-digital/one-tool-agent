import unittest

from brook.values import equals, format_float, is_number, to_str, truthy, type_name


class ValueTests(unittest.TestCase):
    def test_to_str_scalars(self):
        self.assertEqual([to_str(v) for v in (None, True, 3, 2.0, "s")], ["nil", "true", "3", "2.0", "s"])

    def test_nested_strings_quoted(self):
        self.assertEqual(to_str(["a", 1, {"k": "v\n"}]), '["a", 1, {"k": "v\\n"}]')

    def test_float_repr(self):
        self.assertEqual([format_float(x) for x in (0.1, 1e16, 1e-7, float("inf"))], ["0.1", "1e+16", "1e-07", "inf"])
        self.assertEqual(format_float(1 / 3), "0.3333333333333333")

    def test_truthy(self):
        self.assertEqual([truthy(v) for v in (0, 0.0, "", [], None, False, 1, "x", [0])],
                         [False, False, False, False, False, False, True, True, True])

    def test_numbers_equal_across_types(self):
        self.assertTrue(equals(1, 1.0))

    def test_lists_equal(self):
        self.assertTrue(equals([1, [2, "a"]], [1.0, [2, "a"]]))
        self.assertFalse(equals([1, 2], [1, 2, 3]))

    def test_maps_equal(self):
        self.assertTrue(equals({"a": 1}, {"a": 1}))
        self.assertFalse(equals({"a": 1}, {"a": 2}))

    def test_strings_and_numbers_differ(self):
        self.assertFalse(equals("1", 1))

    def test_type_names(self):
        self.assertEqual([type_name(v) for v in (None, False, 1, 1.5, "", [], {})],
                         ["nil", "bool", "int", "float", "string", "list", "map"])

    def test_is_number(self):
        self.assertTrue(is_number(2.5))
        self.assertFalse(is_number("2"))
