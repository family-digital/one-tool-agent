import unittest

from brook.profile import hottest_lines, profile_source
from brook.session import Session


class SessionTests(unittest.TestCase):
    def test_names_carry_over(self):
        s = Session()
        self.assertEqual(s.feed("let x = 2; fn twice(v) { return v * 2; }"), [])
        self.assertEqual(s.feed("print(twice(x) * 10);"), ["40"])
        self.assertEqual(s.names(), ["twice", "x"])

    def test_compile_error_changes_nothing(self):
        s = Session()
        s.feed("let a = 1;")
        self.assertEqual(s.feed("let b = 2; print(zzz);"), ["error: undefined variable 'zzz' (line 1)"])
        self.assertEqual(s.names(), ["a"])

    def test_runtime_error_keeps_earlier_declarations(self):
        s = Session()
        self.assertEqual(s.feed("let a = 1;\nlet b = a // 0;"), ["error: division by zero (line 2)"])
        self.assertEqual(s.value("a"), 1)

    def test_redeclare_is_an_error(self):
        s = Session()
        s.feed("let a = 1;")
        self.assertEqual(s.feed("let a = 2;"), ["error: 'a' is already declared in this scope (line 1)"])

    def test_constants_stay_constant(self):
        s = Session()
        s.feed("const k = 1; fn f() { }")
        self.assertEqual(s.feed("f = 2;"), ["error: cannot assign to constant 'f' (line 1)"])

    def test_step_limit_per_chunk(self):
        s = Session(step_limit=80)
        self.assertEqual(s.feed("let i = 0; while i < 5 { i += 1; }"), [])
        self.assertEqual(s.feed("let j = 0; while j < 5 { j += 1; }"), [])


class ProfileTests(unittest.TestCase):
    def test_counts(self):
        p = profile_source("fn sq(x) { return x * x; }\nlet t = 0;\nfor i in range(4) {\n    t += sq(i);\n}\nprint(t);")
        self.assertEqual(p.output, ["14"])
        self.assertEqual(p.calls, {"print": 1, "range": 1, "sq": 4})
        self.assertEqual(p.ops["ITER_NEXT"], 5)
        self.assertEqual(p.max_frames, 2)
        self.assertEqual(hottest_lines(p, 2), [3, 4])

    def test_error_kept(self):
        p = profile_source("print(1);\nprint([][0]);")
        self.assertEqual(p.output, ["1", "error: list index out of range (line 2)"])
        self.assertGreater(p.steps, 0)
