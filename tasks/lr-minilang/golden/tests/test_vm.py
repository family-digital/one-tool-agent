import unittest

from .support import run


class ArithmeticTests(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(run("let a = 7; let b = 2; print(a + b, a - b, a * b);"), "9 5 14")

    def test_floor_division_runtime(self):
        self.assertEqual(run("let a = -7; let b = 2; print(a // b, a % b);"), "-4 1")

    def test_division_is_float(self):
        self.assertEqual(run("let a = 6; let b = 3; print(a / b, 7 / 2);"), "2.0 3.5")

    def test_power(self):
        self.assertEqual(run("let a = 2; print(a ** 10, a ** -1);"), "1024 0.5")

    def test_unary_minus_and_power(self):
        self.assertEqual(run("let a = 3; print(-a ** 2);"), "-9")

    def test_division_by_zero(self):
        self.assertEqual(run("let z = 0;\nprint(1 / z);"), "error: division by zero (line 2)")

    def test_string_ops(self):
        self.assertEqual(run('let s = "ab"; print(s + "c", s * 2, s * -1 == "");'), "abc abab true")

    def test_add_mismatch(self):
        self.assertEqual(run('let s = "a"; print(s + 1);'), "error: cannot add string and int (line 1)")

    def test_compare_mismatch(self):
        self.assertEqual(run('let s = "a"; print(s < 1);'), "error: cannot compare string and int (line 1)")


class ControlFlowTests(unittest.TestCase):
    def test_if_chain(self):
        src = "for n in [1, 5, 9] { if n < 3 { print(\"lo\"); } elif n < 7 { print(\"mid\"); } else { print(\"hi\"); } }"
        self.assertEqual(run(src), "lo | mid | hi")

    def test_while_break_continue(self):
        src = "let i = 0; let s = 0; while true { i += 1; if i > 6 { break; } if i % 2 == 0 { continue; } s += i; } print(s);"
        self.assertEqual(run(src), "9")

    def test_for_over_string_and_map(self):
        self.assertEqual(run('for c in "ab" { print(c); } for k in {"x": 1, "y": 2} { print(k); }'), "a | b | x | y")

    def test_for_break(self):
        self.assertEqual(run("for n in range(10) { if n == 3 { break; } print(n); } print(\"done\");"), "0 | 1 | 2 | done")

    def test_nested_loops_break_inner(self):
        src = "for a in [1, 2] { for b in [1, 2, 3] { if b == 2 { break; } print(a, b); } }"
        self.assertEqual(run(src), "1 1 | 2 1")

    def test_short_circuit(self):
        src = 'fn boom() { print("boom"); return 1; } print(false and boom(), 0 or "x", 1 and 2);'
        self.assertEqual(run(src), "false x 2")

    def test_block_scope(self):
        self.assertEqual(run("let a = 1; { let a = 2; print(a); } print(a);"), "2 | 1")

    def test_step_limit(self):
        self.assertEqual(run("while true { }", step_limit=500), "error: step limit exceeded (line 1)")


class FunctionTests(unittest.TestCase):
    def test_call(self):
        self.assertEqual(run("fn add(a, b) { return a + b; } print(add(2, 3));"), "5")

    def test_implicit_nil(self):
        self.assertEqual(run("fn f() { } print(f());"), "nil")

    def test_recursion(self):
        self.assertEqual(run("fn fact(n) { if n < 2 { return 1; } return n * fact(n - 1); } print(fact(20));"), "2432902008176640000")

    def test_arity(self):
        self.assertEqual(run("fn f(a) { } f(1, 2);"), "error: f() takes 1 argument(s), got 2 (line 1)")

    def test_not_callable(self):
        self.assertEqual(run("let x = 3; x();"), "error: a int is not callable (line 1)")

    def test_stack_overflow(self):
        self.assertEqual(run("fn f(n) { return f(n + 1); } f(0);", max_depth=50), "error: stack overflow (line 1)")

    def test_closure_counter(self):
        src = "fn make() { let n = 0; fn inc() { n += 1; return n; } return inc; } let c = make(); c(); print(c());"
        self.assertEqual(run(src), "2")

    def test_closure_sees_definition_scope(self):
        src = 'let who = "global"; fn get() { return who; } fn call() { let who = "local"; return get(); } print(call());'
        self.assertEqual(run(src), "global")

    def test_loop_closures_capture_each_iteration(self):
        src = "let fs = []; for i in [1, 2, 3] { push(fs, fn () { return i; }); } print(fs[0](), fs[2]());"
        self.assertEqual(run(src), "1 3")

    def test_anonymous_function_value(self):
        self.assertEqual(run("let f = fn (x) { return x * 2; }; print(f(4), f);"), "8 <fn <anonymous>>")


class CollectionTests(unittest.TestCase):
    def test_list_index(self):
        self.assertEqual(run("let a = [1, 2, 3]; print(a[0], a[-1]);"), "1 3")

    def test_list_index_error(self):
        self.assertEqual(run("let a = [1];\nprint(a[3]);"), "error: list index out of range (line 2)")

    def test_set_index(self):
        self.assertEqual(run("let a = [1, 2]; a[1] += 5; a[0] = 9; print(a);"), "[9, 7]")

    def test_map(self):
        self.assertEqual(run('let m = {"a": 1}; m["b"] = 2; print(m, m["a"]);'), '{"a": 1, "b": 2} 1')

    def test_missing_key(self):
        self.assertEqual(run('let m = {"a": 1}; print(m["z"]);'), 'error: key not found: "z" (line 1)')

    def test_bad_key(self):
        self.assertEqual(run("let m = {}; m[[1]] = 2;"), "error: a list cannot be a map key (line 1)")

    def test_slices(self):
        self.assertEqual(run('let s = "abcdef"; print(s[1:3], s[-2:], s[:2], s[4:1], s[-99:2]);'), "bc ef ab  ab")

    def test_string_immutable(self):
        self.assertEqual(run('let s = "ab"; s[0] = "x";'), "error: strings cannot be changed in place (line 1)")

    def test_list_equality(self):
        self.assertEqual(run("print([1, [2]] == [1, [2]], [1] != [1.0]);"), "true false")
