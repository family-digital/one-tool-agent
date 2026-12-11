"""Generator for cr-tinylang-interp.

Writes data/: the Tally interpreter with four planted bugs, the language
specification, example programs with the output the specification gives, and
the target program. Prints the target program's correct output, computed with
the correct interpreter, and checks that every subset of the bugs changes it.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import importlib
import io
import itertools
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

SRC = {}

SRC["tally/__init__.py"] = '''"""Tally: a small scripting language. See SPEC.md."""

from .runner import run_file, run_source

__all__ = ["run_file", "run_source"]
'''

SRC["tally/errors.py"] = '''class TallyError(Exception):
    """An error in a Tally program, with the line it happened on."""

    def __init__(self, message, line=None):
        self.message = message
        self.line = line
        super().__init__("line {}: {}".format(line, message) if line is not None else message)
'''

SRC["tally/tokens.py"] = '''from dataclasses import dataclass

KEYWORDS = {
    "let", "fn", "return", "if", "else", "while", "for", "in",
    "and", "or", "not", "true", "false", "nil", "break", "continue",
}

# two-character operators first, so the lexer tries them before one-character ones
OPERATORS = ["==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "^", "<", ">", "=",
             "(", ")", "{", "}", "[", "]", ",", ";"]


@dataclass
class Token:
    kind: str      # "int", "str", "name", "kw", "op", "eof"
    value: object
    line: int

    def is_op(self, text):
        return self.kind == "op" and self.value == text

    def is_kw(self, text):
        return self.kind == "kw" and self.value == text
'''

SRC["tally/lexer.py"] = '''from .errors import TallyError
from .tokens import KEYWORDS, OPERATORS, Token

ESCAPES = {"n": "\\n", "t": "\\t", "\\"": "\\"", "\\\\": "\\\\"}


def tokenize(source):
    tokens = []
    i, line, n = 0, 1, len(source)
    while i < n:
        c = source[i]
        if c == "\\n":
            line += 1
            i += 1
        elif c in " \\t\\r":
            i += 1
        elif c == "#":
            while i < n and source[i] != "\\n":
                i += 1
        elif c.isdigit():
            j = i
            while j < n and (source[j].isdigit() or source[j] == "_"):
                j += 1
            tokens.append(Token("int", int(source[i:j].replace("_", "")), line))
            i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            tokens.append(Token("kw" if word in KEYWORDS else "name", word, line))
            i = j
        elif c == \'"\':
            j = i + 1
            out = []
            while True:
                if j >= n or source[j] == "\\n":
                    raise TallyError("unterminated string", line)
                if source[j] == \'"\':
                    break
                if source[j] == "\\\\":
                    if j + 1 >= n or source[j + 1] not in ESCAPES:
                        raise TallyError("bad escape in string", line)
                    out.append(ESCAPES[source[j + 1]])
                    j += 2
                else:
                    out.append(source[j])
                    j += 1
            tokens.append(Token("str", "".join(out), line))
            i = j + 1
        else:
            for op in OPERATORS:
                if source.startswith(op, i):
                    tokens.append(Token("op", op, line))
                    i += len(op)
                    break
            else:
                raise TallyError("unexpected character {!r}".format(c), line)
    tokens.append(Token("eof", None, line))
    return tokens
'''

SRC["tally/ast_nodes.py"] = '''from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class Node:
    line: int


# ---- expressions
@dataclass
class Literal(Node):
    value: Any


@dataclass
class Name(Node):
    name: str


@dataclass
class ListLit(Node):
    items: List[Node]


@dataclass
class Unary(Node):
    op: str
    operand: Node


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node


@dataclass
class Logical(Node):
    op: str            # "and" / "or"
    left: Node
    right: Node


@dataclass
class Call(Node):
    callee: Node
    args: List[Node]


@dataclass
class Index(Node):
    target: Node
    index: Node


@dataclass
class FnExpr(Node):
    name: Optional[str]
    params: List[str]
    body: List[Node]


# ---- statements
@dataclass
class Let(Node):
    name: str
    value: Node


@dataclass
class Assign(Node):
    target: Node       # Name or Index
    value: Node


@dataclass
class ExprStmt(Node):
    expr: Node


@dataclass
class If(Node):
    cond: Node
    then: List[Node]
    otherwise: Optional[List[Node]]


@dataclass
class While(Node):
    cond: Node
    body: List[Node]


@dataclass
class For(Node):
    name: str
    iterable: Node
    body: List[Node]


@dataclass
class Return(Node):
    value: Optional[Node]


@dataclass
class Break(Node):
    pass


@dataclass
class Continue(Node):
    pass


@dataclass
class FnDecl(Node):
    fn: FnExpr
'''

SRC["tally/parser.py"] = '''from . import ast_nodes as A
from .errors import TallyError
from .lexer import tokenize

COMPARISONS = ("==", "!=", "<", "<=", ">", ">=")


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    # ---------------------------------------------------------- helpers
    def peek(self):
        return self.tokens[self.pos]

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def match_op(self, *ops):
        tok = self.peek()
        if tok.kind == "op" and tok.value in ops:
            self.pos += 1
            return tok
        return None

    def match_kw(self, word):
        tok = self.peek()
        if tok.is_kw(word):
            self.pos += 1
            return tok
        return None

    def expect_op(self, op):
        tok = self.peek()
        if not tok.is_op(op):
            raise TallyError("expected {!r}, found {!r}".format(op, tok.value), tok.line)
        self.pos += 1
        return tok

    def expect_name(self):
        tok = self.peek()
        if tok.kind != "name":
            raise TallyError("expected a name, found {!r}".format(tok.value), tok.line)
        self.pos += 1
        return tok.value

    # ---------------------------------------------------------- statements
    def program(self):
        out = []
        while self.peek().kind != "eof":
            out.append(self.statement())
        return out

    def block(self):
        self.expect_op("{")
        out = []
        while not self.peek().is_op("}"):
            if self.peek().kind == "eof":
                raise TallyError("unterminated block", self.peek().line)
            out.append(self.statement())
        self.expect_op("}")
        return out

    def statement(self):
        tok = self.peek()
        if tok.is_kw("let"):
            self.advance()
            name = self.expect_name()
            self.expect_op("=")
            value = self.expression()
            self.expect_op(";")
            return A.Let(tok.line, name, value)
        if tok.is_kw("fn") and self.tokens[self.pos + 1].kind == "name":
            self.advance()
            name = self.expect_name()
            return A.FnDecl(tok.line, self.function_rest(tok.line, name))
        if tok.is_kw("if"):
            self.advance()
            self.expect_op("(")
            cond = self.expression()
            self.expect_op(")")
            then = self.block()
            otherwise = None
            if self.match_kw("else"):
                if self.peek().is_kw("if"):
                    otherwise = [self.statement()]
                else:
                    otherwise = self.block()
            return A.If(tok.line, cond, then, otherwise)
        if tok.is_kw("while"):
            self.advance()
            self.expect_op("(")
            cond = self.expression()
            self.expect_op(")")
            return A.While(tok.line, cond, self.block())
        if tok.is_kw("for"):
            self.advance()
            name = self.expect_name()
            if not self.match_kw("in"):
                raise TallyError("expected 'in' after the loop variable", tok.line)
            iterable = self.expression()
            return A.For(tok.line, name, iterable, self.block())
        if tok.is_kw("return"):
            self.advance()
            value = None
            if not self.peek().is_op(";"):
                value = self.expression()
            self.expect_op(";")
            return A.Return(tok.line, value)
        if tok.is_kw("break"):
            self.advance()
            self.expect_op(";")
            return A.Break(tok.line)
        if tok.is_kw("continue"):
            self.advance()
            self.expect_op(";")
            return A.Continue(tok.line)
        expr = self.expression()
        if self.match_op("="):
            if not isinstance(expr, (A.Name, A.Index)):
                raise TallyError("cannot assign to this expression", tok.line)
            value = self.expression()
            self.expect_op(";")
            return A.Assign(tok.line, expr, value)
        self.expect_op(";")
        return A.ExprStmt(tok.line, expr)

    def function_rest(self, line, name):
        self.expect_op("(")
        params = []
        if not self.peek().is_op(")"):
            params.append(self.expect_name())
            while self.match_op(","):
                params.append(self.expect_name())
        self.expect_op(")")
        if len(set(params)) != len(params):
            raise TallyError("duplicate parameter name", line)
        return A.FnExpr(line, name, params, self.block())

    # ---------------------------------------------------------- expressions
    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while True:
            tok = self.match_kw("or")
            if not tok:
                return left
            left = A.Logical(tok.line, "or", left, self.and_expr())

    def and_expr(self):
        left = self.not_expr()
        while True:
            tok = self.match_kw("and")
            if not tok:
                return left
            left = A.Logical(tok.line, "and", left, self.not_expr())

    def not_expr(self):
        tok = self.match_kw("not")
        if tok:
            return A.Unary(tok.line, "not", self.not_expr())
        return self.comparison()

    def comparison(self):
        left = self.additive()
        tok = self.match_op(*COMPARISONS)
        if tok:
            left = A.Binary(tok.line, tok.value, left, self.additive())
            if self.peek().kind == "op" and self.peek().value in COMPARISONS:
                raise TallyError("comparisons do not chain", self.peek().line)
        return left

    def additive(self):
        left = self.multiplicative()
        while True:
            tok = self.match_op("+", "-")
            if not tok:
                return left
            left = A.Binary(tok.line, tok.value, left, self.multiplicative())

    def multiplicative(self):
        left = self.unary()
        while True:
            tok = self.match_op("*", "/", "%")
            if not tok:
                return left
            left = A.Binary(tok.line, tok.value, left, self.unary())

    def unary(self):
        tok = self.match_op("-")
        if tok:
            return A.Unary(tok.line, "-", self.unary())
        return self.power()

    def power(self):
        base = self.postfix()
        tok = self.match_op("^")
        if tok:
            return A.Binary(tok.line, "^", base, self.unary())
        return base

    def postfix(self):
        expr = self.primary()
        while True:
            tok = self.match_op("(", "[")
            if not tok:
                return expr
            if tok.value == "(":
                args = []
                if not self.peek().is_op(")"):
                    args.append(self.expression())
                    while self.match_op(","):
                        args.append(self.expression())
                self.expect_op(")")
                expr = A.Call(tok.line, expr, args)
            else:
                index = self.expression()
                self.expect_op("]")
                expr = A.Index(tok.line, expr, index)

    def primary(self):
        tok = self.advance()
        if tok.kind in ("int", "str"):
            return A.Literal(tok.line, tok.value)
        if tok.kind == "name":
            return A.Name(tok.line, tok.value)
        if tok.is_kw("true"):
            return A.Literal(tok.line, True)
        if tok.is_kw("false"):
            return A.Literal(tok.line, False)
        if tok.is_kw("nil"):
            return A.Literal(tok.line, None)
        if tok.is_kw("fn"):
            return self.function_rest(tok.line, None)
        if tok.is_op("("):
            expr = self.expression()
            self.expect_op(")")
            return expr
        if tok.is_op("["):
            items = []
            if not self.peek().is_op("]"):
                items.append(self.expression())
                while self.match_op(","):
                    items.append(self.expression())
            self.expect_op("]")
            return A.ListLit(tok.line, items)
        raise TallyError("unexpected {!r}".format(tok.value), tok.line)


def parse(source):
    return Parser(tokenize(source)).program()
'''

SRC["tally/env.py"] = '''from .errors import TallyError


class Environment:
    """A scope: names bound in it, and the enclosing scope."""

    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def define(self, name, value, line=None):
        if name in self.vars:
            raise TallyError("{} is already declared in this scope".format(name), line)
        self.vars[name] = value

    def find(self, name):
        env = self
        while env is not None:
            if name in env.vars:
                return env
            env = env.parent
        return None

    def lookup(self, name, line=None):
        env = self.find(name)
        if env is None:
            raise TallyError("undefined name {}".format(name), line)
        return env.vars[name]

    def assign(self, name, value, line=None):
        env = self.find(name)
        if env is None:
            raise TallyError("assignment to undeclared name {}".format(name), line)
        env.vars[name] = value
'''

SRC["tally/values.py"] = '''from .errors import TallyError


class Function:
    def __init__(self, node, closure):
        self.node = node
        self.closure = closure

    @property
    def name(self):
        return self.node.name or "<anonymous>"


class Builtin:
    def __init__(self, name, fn, arity):
        self.name = name
        self.fn = fn
        self.arity = arity   # None = any number of arguments


def truthy(value):
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, int):
        return value != 0
    if isinstance(value, (str, list)):
        return len(value) > 0
    return True


def type_name(value):
    if value is None:
        return "nil"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    return "function"


def show(value, nested=False):
    if value is None:
        return "nil"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return \'"\' + value + \'"\' if nested else value
    if isinstance(value, list):
        return "[" + ", ".join(show(v, True) for v in value) + "]"
    if isinstance(value, (Function, Builtin)):
        return "<fn " + value.name + ">"
    raise TallyError("cannot show a value of Python type " + type(value).__name__)


def equal(a, b):
    if type_name(a) != type_name(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (Function, Builtin)):
        return a is b
    return a == b
'''

SRC["tally/arith.py"] = '''from .errors import TallyError


def _ints(op, a, b, line):
    if not (isinstance(a, int) and not isinstance(a, bool) and isinstance(b, int) and not isinstance(b, bool)):
        raise TallyError("operator {} needs two ints".format(op), line)


def div(a, b, line=None):
    _ints("/", a, b, line)
    if b == 0:
        raise TallyError("division by zero", line)
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def mod(a, b, line=None):
    _ints("%", a, b, line)
    if b == 0:
        raise TallyError("division by zero", line)
    return a - b * div(a, b, line)


def power(a, b, line=None):
    _ints("^", a, b, line)
    if b < 0:
        raise TallyError("negative exponent", line)
    return a ** b
'''

SRC["tally/builtins.py"] = '''from .errors import TallyError
from .values import Builtin, show, type_name


def _len(args, line):
    v = args[0]
    if not isinstance(v, (str, list)):
        raise TallyError("len() of " + type_name(v), line)
    return len(v)


def _push(args, line):
    lst, v = args
    if not isinstance(lst, list):
        raise TallyError("push() needs a list", line)
    lst.append(v)
    return None


def _pop(args, line):
    lst = args[0]
    if not isinstance(lst, list) or not lst:
        raise TallyError("pop() needs a non-empty list", line)
    return lst.pop()


def _str(args, line):
    return show(args[0])


def _int(args, line):
    v = args[0]
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise TallyError("int() of " + type_name(v), line)
    try:
        return int(v)
    except ValueError:
        raise TallyError("int() of a non-numeric string", line) from None


def _abs(args, line):
    v = args[0]
    if isinstance(v, bool) or not isinstance(v, int):
        raise TallyError("abs() of " + type_name(v), line)
    return abs(v)


def _type(args, line):
    return type_name(args[0])


def make_builtins(out):
    def _print(args, line):
        out.append(" ".join(show(a) for a in args))
        return None

    table = [
        Builtin("print", _print, None),
        Builtin("len", _len, 1),
        Builtin("push", _push, 2),
        Builtin("pop", _pop, 1),
        Builtin("str", _str, 1),
        Builtin("int", _int, 1),
        Builtin("abs", _abs, 1),
        Builtin("type", _type, 1),
    ]
    return {b.name: b for b in table}
'''

SRC["tally/interp.py"] = '''from . import ast_nodes as A
from .arith import div, mod, power
from .env import Environment
from .errors import TallyError
from .values import Builtin, Function, equal, truthy, type_name


class _Return(Exception):
    def __init__(self, value):
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


MAX_DEPTH = 400


class Interpreter:
    def __init__(self, globals_env):
        self.globals = globals_env
        self.depth = 0

    # ---------------------------------------------------------- statements
    def run(self, program):
        for stmt in program:
            self.execute(stmt, self.globals)

    def execute_block(self, stmts, env):
        for stmt in stmts:
            self.execute(stmt, env)

    def execute(self, node, env):
        if isinstance(node, A.ExprStmt):
            self.evaluate(node.expr, env)
        elif isinstance(node, A.Let):
            env.define(node.name, self.evaluate(node.value, env), node.line)
        elif isinstance(node, A.Assign):
            value = self.evaluate(node.value, env)
            if isinstance(node.target, A.Name):
                env.assign(node.target.name, value, node.line)
            else:
                target = self.evaluate(node.target.target, env)
                index = self.evaluate(node.target.index, env)
                self.check_index(target, index, node.line)
                if not isinstance(target, list):
                    raise TallyError("only list elements can be assigned", node.line)
                target[index] = value
        elif isinstance(node, A.FnDecl):
            env.define(node.fn.name, Function(node.fn, env), node.line)
        elif isinstance(node, A.If):
            if truthy(self.evaluate(node.cond, env)):
                self.execute_block(node.then, Environment(env))
            elif node.otherwise is not None:
                self.execute_block(node.otherwise, Environment(env))
        elif isinstance(node, A.While):
            while truthy(self.evaluate(node.cond, env)):
                try:
                    self.execute_block(node.body, Environment(env))
                except _Break:
                    break
                except _Continue:
                    continue
        elif isinstance(node, A.For):
            self.execute_for(node, env)
        elif isinstance(node, A.Return):
            raise _Return(None if node.value is None else self.evaluate(node.value, env))
        elif isinstance(node, A.Break):
            raise _Break()
        elif isinstance(node, A.Continue):
            raise _Continue()
        else:
            raise TallyError("unknown statement " + type(node).__name__, node.line)

    def execute_for(self, node, env):
        items = self.iteration_items(node, env)
        for item in items:
            scope = Environment(env)
            scope.define(node.name, item, node.line)
            try:
                self.execute_block(node.body, scope)
            except _Break:
                break
            except _Continue:
                continue

    def iteration_items(self, node, env):
        it = node.iterable
        if isinstance(it, A.Call) and isinstance(it.callee, A.Name) and it.callee.name == "range" \\
                and env.find("range") is None:
            args = [self.evaluate(a, env) for a in it.args]
            if len(args) not in (1, 2) or any(isinstance(a, bool) or not isinstance(a, int) for a in args):
                raise TallyError("range() takes one or two ints", node.line)
            lo, hi = (0, args[0]) if len(args) == 1 else args
            return range(lo, hi)
        value = self.evaluate(it, env)
        if isinstance(value, list):
            return list(value)
        if isinstance(value, str):
            return list(value)
        raise TallyError("cannot iterate over " + type_name(value), node.line)

    # ---------------------------------------------------------- expressions
    def evaluate(self, node, env):
        if isinstance(node, A.Literal):
            return node.value
        if isinstance(node, A.Name):
            return env.lookup(node.name, node.line)
        if isinstance(node, A.ListLit):
            return [self.evaluate(item, env) for item in node.items]
        if isinstance(node, A.Unary):
            value = self.evaluate(node.operand, env)
            if node.op == "not":
                return not truthy(value)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TallyError("unary - needs an int", node.line)
            return -value
        if isinstance(node, A.Logical):
            left = self.evaluate(node.left, env)
            if node.op == "or":
                return left if truthy(left) else self.evaluate(node.right, env)
            return self.evaluate(node.right, env) if truthy(left) else left
        if isinstance(node, A.Binary):
            return self.binary(node, self.evaluate(node.left, env), self.evaluate(node.right, env))
        if isinstance(node, A.Index):
            target = self.evaluate(node.target, env)
            index = self.evaluate(node.index, env)
            self.check_index(target, index, node.line)
            return target[index]
        if isinstance(node, A.Call):
            callee = self.evaluate(node.callee, env)
            args = [self.evaluate(a, env) for a in node.args]
            return self.call(callee, args, node.line)
        if isinstance(node, A.FnExpr):
            return Function(node, env)
        raise TallyError("unknown expression " + type(node).__name__, node.line)

    def check_index(self, target, index, line):
        if not isinstance(target, (list, str)):
            raise TallyError("cannot index " + type_name(target), line)
        if isinstance(index, bool) or not isinstance(index, int):
            raise TallyError("index must be an int", line)
        if not 0 <= index < len(target):
            raise TallyError("index {} out of range for length {}".format(index, len(target)), line)

    def binary(self, node, a, b):
        op, line = node.op, node.line
        if op == "+":
            if isinstance(a, str) and isinstance(b, str):
                return a + b
            if isinstance(a, list) and isinstance(b, list):
                return a + b
            if type_name(a) == "int" and type_name(b) == "int":
                return a + b
            raise TallyError("cannot add {} and {}".format(type_name(a), type_name(b)), line)
        if op == "==":
            return equal(a, b)
        if op == "!=":
            return not equal(a, b)
        if op in ("<", "<=", ">", ">="):
            if not ((type_name(a) == type_name(b) == "int") or (type_name(a) == type_name(b) == "str")):
                raise TallyError("cannot compare {} and {}".format(type_name(a), type_name(b)), line)
            return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
        if op == "*":
            if type_name(a) == "str" and type_name(b) == "int":
                return a * max(b, 0)
            if type_name(a) == type_name(b) == "int":
                return a * b
            raise TallyError("cannot multiply {} and {}".format(type_name(a), type_name(b)), line)
        if op == "-":
            if type_name(a) == type_name(b) == "int":
                return a - b
            raise TallyError("cannot subtract {} from {}".format(type_name(b), type_name(a)), line)
        if op == "/":
            return div(a, b, line)
        if op == "%":
            return mod(a, b, line)
        if op == "^":
            return power(a, b, line)
        raise TallyError("unknown operator " + op, line)

    def call(self, callee, args, line):
        if isinstance(callee, Builtin):
            if callee.arity is not None and len(args) != callee.arity:
                raise TallyError("{}() takes {} argument(s), got {}".format(callee.name, callee.arity, len(args)), line)
            return callee.fn(args, line)
        if not isinstance(callee, Function):
            raise TallyError("cannot call " + type_name(callee), line)
        params = callee.node.params
        if len(args) != len(params):
            raise TallyError("{}() takes {} argument(s), got {}".format(callee.name, len(params), len(args)), line)
        scope = Environment(callee.closure)
        for name, value in zip(params, args):
            scope.define(name, value, line)
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise TallyError("call depth limit exceeded", line)
        try:
            self.execute_block(callee.node.body, scope)
        except _Return as ret:
            return ret.value
        except (_Break, _Continue):
            raise TallyError("break/continue outside a loop", line) from None
        finally:
            self.depth -= 1
        return None
'''

SRC["tally/runner.py"] = '''import sys

from .builtins import make_builtins
from .env import Environment
from .interp import Interpreter
from .parser import parse


def run_source(source):
    """Run a Tally program and return everything it printed, one line per print."""
    out = []
    env = Environment()
    for name, builtin in make_builtins(out).items():
        env.define(name, builtin)
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 20000))
    try:
        Interpreter(env).run(parse(source))
    finally:
        sys.setrecursionlimit(old)
    return "".join(line + "\\n" for line in out)


def run_file(path):
    with open(path) as fh:
        return run_source(fh.read())


if __name__ == "__main__":
    sys.stdout.write(run_file(sys.argv[1]))
'''

SPEC = r'''# Tally language specification (version 1.2)

Tally is a small dynamically typed scripting language. This document is the
reference: where an implementation and this document disagree, the
implementation is wrong.

## Lexical structure

* A program is a sequence of statements. Blanks, tabs and newlines separate tokens.
* `#` starts a comment that runs to the end of the line.
* Integer literals are decimal digits; `_` may be used as a separator (`1_000`).
* String literals are written in double quotes; the escapes are `\n`, `\t`, `\"`, `\\`.
* Keywords: `let fn return if else while for in and or not true false nil break continue`.

## Values

`int` (arbitrary precision), `str`, `bool` (`true`, `false`), `nil`, `list`
(mutable, shared by reference) and `function`.

Falsy values are `false`, `nil`, `0`, `""` and `[]`. Every other value is truthy.

## Statements

* `let NAME = EXPR;` declares a new name in the current scope. Declaring a
  name twice in the same scope is an error; an inner scope may shadow an outer one.
* `NAME = EXPR;` assigns to the nearest enclosing declaration of NAME; it is an
  error if there is none. `LIST[I] = EXPR;` replaces an element.
* `EXPR;` evaluates an expression for its effect.
* `fn NAME(P1, P2, ...) { ... }` declares a function in the current scope.
* `if (EXPR) { ... } else { ... }`; `else if` chains are allowed.
* `while (EXPR) { ... }`.
* `for NAME in EXPR { ... }` iterates over a list (the elements it holds when
  the loop starts), over the characters of a string, or over `range(N)` /
  `range(A, B)`, which yields A, A+1, ..., B-1 (`range(N)` is `range(0, N)`).
  `range` exists only in this position.
* `return EXPR;` / `return;` (gives `nil`), `break;`, `continue;`.

Every block `{ ... }` is a new scope. In particular, **each iteration of a
`for` loop runs in a fresh scope in which the loop variable is a new binding**:
a function created in one iteration keeps seeing that iteration's value,
whatever later iterations do. A function created in the body of a `while`
loop captures that iteration's block scope in the same way.

## Functions

Functions are values. `fn (P1, ...) { ... }` is an anonymous function
expression. A function closes over the scope in which it was created, by
reference: it sees later assignments to those variables, and its own
assignments are seen by others. Arguments are evaluated left to right, before
the call. A function that ends without `return` gives `nil`. Calls deeper than
400 levels are an error.

## Expressions and operators

From lowest to highest precedence:

| level | operators | associativity |
|---|---|---|
| 1 | `or` | left |
| 2 | `and` | left |
| 3 | `not` (prefix) | - |
| 4 | `==  !=  <  <=  >  >=` | do not chain: `a < b < c` is an error |
| 5 | `+  -` | left |
| 6 | `*  /  %` | left |
| 7 | `-` (prefix negation) | - |
| 8 | `^` (power) | right |
| 9 | call `f(...)`, index `x[i]` | left |

So `-2^2` is `-(2^2)` = -4, `2^3^2` is `2^(3^2)` = 512, and `2^-1` is an error
(the exponent may be written with a prefix minus, but it must not be negative).

* `and` and `or` short-circuit: the right operand is evaluated only when the
  left one does not decide the result. The result is the deciding operand
  itself, not a converted bool: `0 or "x"` is `"x"`, `[] and f()` is `[]`
  (and `f` is not called).
* `not` gives a bool.
* `+` adds two ints, concatenates two strings or two lists (giving a new
  list). `*` multiplies two ints, or repeats a string (`"ab" * 3`).
* `/` is integer division that **truncates toward zero**: `7 / 2` is 3,
  `-7 / 2` is -3, `7 / -2` is -3. Division by zero is an error.
* `%` is the remainder of that division, so `a == (a / b) * b + a % b` always
  holds: the result has the sign of the left operand. `-7 % 3` is -1,
  `7 % -3` is 1.
* `^` raises an int to a non-negative int power.
* `==` and `!=` compare values of any type; lists are equal when their
  elements are equal; values of different types are never equal (`1 == true`
  is false). Ordering comparisons need two ints or two strings.
* Indexes start at 0; an index outside the list or string is an error.

## Built-in functions

`print(V, ...)` writes its arguments separated by one blank, then a newline.
Strings print without quotes at top level and with quotes inside lists;
`nil`, `true`, `false` print as those words; lists print as `[1, "a", nil]`.

`len(X)`, `push(LIST, V)` (appends, gives nil), `pop(LIST)` (removes and
gives the last element), `str(V)` (the text `print` would write), `int(S)`,
`abs(N)`, `type(V)` (one of `"int" "str" "bool" "nil" "list" "function"`).
'''

EXAMPLES = {}

EXAMPLES["hello"] = '''# greetings
let who = "world";
print("hello,", who);
print("len", len(who), type(who));
print([1, "two", nil, true, [3]]);
'''

EXAMPLES["arith"] = '''print(7 + 5 * 2, (7 + 5) * 2);
print(17 / 5, 17 % 5);
print(-17 / 5, -17 % 5);
print(17 / -5, 17 % -5);
print(-17 / -5, -17 % -5);
let a = -45;
let b = 7;
print(a == (a / b) * b + a % b);
print(1_000_000 * 1_000_000);
'''

EXAMPLES["power"] = '''print(2 ^ 10);
print(-2 ^ 2);
print((-2) ^ 3);
print(2 ^ 3 ^ 2);
print(3 * 2 ^ 2);
let e = 2;
print(10 ^ e ^ e);
'''

EXAMPLES["closures"] = '''fn make_counter() {
  let n = 0;
  fn inc() { n = n + 1; return n; }
  return inc;
}
let c1 = make_counter();
let c2 = make_counter();
c1(); c1();
print(c1(), c2());
let base = 10;
let addb = fn (x) { return x + base; };
base = 20;
print(addb(1));
'''

EXAMPLES["lists"] = '''let xs = [];
push(xs, 3);
push(xs, 1);
push(xs, 2);
print(xs, len(xs));
xs[0] = 9;
let ys = xs;
push(ys, 4);
print(xs);
print(pop(xs), xs);
print([1, 2] + [3], [1, [2]] == [1, [2]], 1 == true);
'''

EXAMPLES["recursion"] = '''fn fib(n) {
  if (n < 2) { return n; }
  return fib(n - 1) + fib(n - 2);
}
let out = [];
for i in range(12) { push(out, fib(i)); }
print(out);
fn gcd(a, b) {
  if (b == 0) { return a; }
  return gcd(b, a % b);
}
print(gcd(1071, 462), gcd(462, 1071));
'''

EXAMPLES["strings"] = '''let s = "ab";
print(s + "cd", s * 3, len(s * 3));
let r = "";
for ch in "tally" { r = ch + r; }
print(r);
print(str(42) + "!", int("17") + 1, str([1, "x"]));
print("a\\tb\\"c\\"");
'''

EXAMPLES["truthiness"] = '''print(0 or "x", "" or 0, [] or [1]);
print(1 and 2, nil and 3, 0 and 4);
print(not 0, not [1], not "");
if ([]) { print("yes"); } else { print("no"); }
'''

EXAMPLES["scopes"] = '''let x = 1;
if (true) {
  let x = 2;
  print("inner", x);
  x = 3;
  print("inner", x);
}
print("outer", x);
let i = 0;
let total = 0;
while (i < 5) {
  let sq = i * i;
  total = total + sq;
  i = i + 1;
}
print(total);
'''

EXAMPLES["loops"] = '''let xs = [5, 3, 8];
let s = 0;
for v in xs {
  if (v == 3) { continue; }
  s = s + v;
}
print(s);
for v in xs { push(xs, v); if (len(xs) > 10) { break; } }
print(len(xs));
let n = 0;
while (true) { n = n + 1; if (n >= 4) { break; } }
print(n);
for i in range(3, 6) { print(i); }
'''

MAIN = '''# workload: mixes a seeded generator through a few small kernels
let M = 1_000_000_007;
let seed = 20261208;

fn rnd() {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return seed - 1073741824;
}

let probes = 0;
fn probe(v) {
  probes = probes + 1;
  return v % 3 == 0;
}

let mixers = [];
for k in range(8) {
  push(mixers, fn (x) { return x * 31 + k * k + 1; });
}

let hist = [];
for j in range(25) { push(hist, 0); }

fn fold(xs) {
  let h = 17;
  for x in xs { h = (h * 131 + x) % M; }
  return h;
}

let acc = 7;
let window = [];
let step = 0;
while (step < 12000) {
  let r = rnd();
  let q = r / 977;
  let m = r % 13;
  hist[m + 12] = hist[m + 12] + 1;
  let t = mixers[step % 8](q % 1000);
  acc = (acc * 131 + t + m) % M;
  if (r > 0 or probe(r)) {
    acc = (acc + 2 ^ 3 ^ (step % 3)) % M;
  }
  if (m < 0 and probe(q)) {
    acc = (acc * 3 + 1) % M;
  }
  push(window, acc % 1000);
  if (len(window) > 16) {
    acc = (acc + fold(window)) % M;
    window = [];
  }
  step = step + 1;
}
print(acc, probes, fold(hist));
'''

BUGS = [
    ("tally/arith.py",
     "    return a - b * div(a, b, line)\n",
     "    return a % b\n"),
    ("tally/parser.py",
     '''    def power(self):
        base = self.postfix()
        tok = self.match_op("^")
        if tok:
            return A.Binary(tok.line, "^", base, self.unary())
        return base
''',
     '''    def power(self):
        base = self.postfix()
        while True:
            tok = self.match_op("^")
            if not tok:
                return base
            base = A.Binary(tok.line, "^", base, self.postfix())
'''),
    ("tally/interp.py",
     '''        items = self.iteration_items(node, env)
        for item in items:
            scope = Environment(env)
            scope.define(node.name, item, node.line)
            try:
                self.execute_block(node.body, scope)
''',
     '''        items = self.iteration_items(node, env)
        scope = Environment(env)
        scope.define(node.name, None, node.line)
        for item in items:
            scope.assign(node.name, item, node.line)
            try:
                self.execute_block(node.body, Environment(scope))
'''),
    ("tally/interp.py",
     '''            left = self.evaluate(node.left, env)
            if node.op == "or":
                return left if truthy(left) else self.evaluate(node.right, env)
            return self.evaluate(node.right, env) if truthy(left) else left
''',
     '''            left = self.evaluate(node.left, env)
            right = self.evaluate(node.right, env)
            if node.op == "or":
                return left if truthy(left) else right
            return right if truthy(left) else left
'''),
]

# the power bug also stops "2^-1"-style exponents parsing; keep examples free of that
EXPECTED_FAILING = {"arith", "power"}


def broken(src, bugs):
    out = dict(src)
    for path, old, new in bugs:
        assert out[path].count(old) == 1, (path, old[:40])
        out[path] = out[path].replace(old, new)
    return out


def write_tree(root, files):
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)


def load(root):
    for name in list(sys.modules):
        if name == "tally" or name.startswith("tally."):
            del sys.modules[name]
    sys.path.insert(0, root)
    try:
        return importlib.import_module("tally.runner")
    finally:
        sys.path.remove(root)


def main():
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    write_tree(DATA, broken(SRC, BUGS))
    with open(os.path.join(DATA, "SPEC.md"), "w") as fh:
        fh.write(SPEC)
    with open(os.path.join(DATA, "main.tl"), "w") as fh:
        fh.write(MAIN)
    with tempfile.TemporaryDirectory() as tmp:
        good = os.path.join(tmp, "good")
        write_tree(good, SRC)
        runner = load(good)
        os.makedirs(os.path.join(DATA, "examples"))
        for name, prog in EXAMPLES.items():
            out = runner.run_source(prog)
            with open(os.path.join(DATA, "examples", name + ".tl"), "w") as fh:
                fh.write(prog)
            with open(os.path.join(DATA, "examples", name + ".out"), "w") as fh:
                fh.write(out)
        truth = runner.run_source(MAIN).strip()
        print("examples written:", len(EXAMPLES), file=sys.stderr)

        # the fully broken interpreter must fail exactly the expected examples
        bad = load(DATA)
        failing = set()
        for name, prog in EXAMPLES.items():
            try:
                got = bad.run_source(prog)
            except Exception as exc:  # noqa: BLE001 - recorded as a failure
                got = "error: %s" % exc
            if got != open(os.path.join(DATA, "examples", name + ".out")).read():
                failing.add(name)
        assert failing == EXPECTED_FAILING, failing
        # every subset of the bugs must change the target's output
        seen = {truth}
        for k in range(1, len(BUGS) + 1):
            for combo in itertools.combinations(range(len(BUGS)), k):
                root = os.path.join(tmp, "b" + "".join(map(str, combo)))
                write_tree(root, broken(SRC, [BUGS[i] for i in combo]))
                try:
                    got = load(root).run_source(MAIN).strip()
                except Exception as exc:  # noqa: BLE001
                    got = "error: %s" % exc
                print("  bugs %s -> %s" % (combo, got), file=sys.stderr)
                assert got not in seen, ("collision", combo)
                seen.add(got)
    print(truth)


if __name__ == "__main__":
    main()
