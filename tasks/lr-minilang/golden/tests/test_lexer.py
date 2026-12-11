import unittest

from brook.errors import LexError
from brook.lexer import tokenize


def kinds(src):
    return [(t.kind, t.value) for t in tokenize(src)][:-1]


class LexerTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(kinds("12 3.5 1_000 0x1F 2e3"), [("int", 12), ("float", 3.5), ("int", 1000), ("int", 31), ("float", 2000.0)])

    def test_bad_underscore(self):
        with self.assertRaises(LexError):
            tokenize("1__0")
        with self.assertRaises(LexError):
            tokenize("10_")

    def test_exponent_needs_digits(self):
        self.assertEqual(kinds("7e x"), [("int", 7), ("name", "e"), ("name", "x")])

    def test_dot_needs_digit(self):
        with self.assertRaises(LexError):
            tokenize("3.x")

    def test_unicode_escape(self):
        self.assertEqual(kinds(r'"\u{41}\u{e9}"')[0][1], "A\u00e9")

    def test_names_and_keywords(self):
        self.assertEqual(kinds("let x_1 = nil;")[:3], [("keyword", "let"), ("name", "x_1"), ("op", "=")])

    def test_longest_operator(self):
        self.assertEqual([v for _, v in kinds("a **= b // c <= d")], ["a", "**=", "b", "//", "c", "<=", "d"])

    def test_simple_escapes(self):
        self.assertEqual(kinds(r'"a\tb\n\"q\"\\"')[0][1], 'a\tb\n"q"\\')

    def test_unknown_escape(self):
        with self.assertRaises(LexError):
            tokenize(r'"\q"')

    def test_unterminated(self):
        with self.assertRaises(LexError):
            tokenize('"abc')

    def test_newline_in_string(self):
        with self.assertRaises(LexError):
            tokenize('"ab\ncd"')

    def test_comment_skipped(self):
        self.assertEqual(kinds("1 # one\n2"), [("int", 1), ("int", 2)])

    def test_lines(self):
        toks = tokenize("a\n  b\n\nc")
        self.assertEqual([(t.line, t.col) for t in toks[:3]], [(1, 1), (2, 3), (4, 1)])

    def test_unexpected_character(self):
        with self.assertRaises(LexError) as ctx:
            tokenize("a\n$")
        self.assertEqual(ctx.exception.line, 2)
