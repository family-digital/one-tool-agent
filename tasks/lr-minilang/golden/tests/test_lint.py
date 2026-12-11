import unittest

from brook.lint import lint


class LintTests(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(lint("let a = 1; print(a);"), [])

    def test_unused(self):
        self.assertEqual(lint("let a = 1;\nlet _b = 2;\nfn f(p) { let q = 0; q = 1; }\nf(a);"),
                         [(3, "unused variable 'q'")])

    def test_compound_assignment_reads(self):
        self.assertEqual(lint("let n = 0; n += 1;"), [])

    def test_shadowing(self):
        warnings = lint("let x = 1;\n{ let x = 2; print(x); }\nlet len = 3;\nprint(x, len);")
        self.assertEqual(warnings, [(2, "'x' shadows an outer name"), (3, "'len' shadows a builtin")])

    def test_loop_variable_shadows(self):
        self.assertEqual(lint("let i = 0;\nfor i in [1] { print(i); }\nprint(i);"), [(2, "'i' shadows an outer name")])

    def test_unreachable_once(self):
        src = "fn f() {\n return 1;\n print(2);\n print(3);\n}\nf();"
        self.assertEqual(lint(src), [(3, "unreachable code")])

    def test_constant_conditions(self):
        src = "if 0 { }\nwhile true { break; }\nwhile 1 { break; }\nif x { } elif \"s\" { }"
        self.assertEqual(lint(src), [(1, "condition is always false"), (3, "condition is always true"), (4, "condition is always true")])

    def test_parse_error(self):
        self.assertEqual(lint("let = 1;"), [(1, "expected a name after 'let', found '='")])
