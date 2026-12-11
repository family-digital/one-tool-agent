"""Warnings about programs that compile but are probably wrong.

``lint(source)`` returns ``[(line, message), ...]`` sorted by line, then
message.  It assumes the program passes the resolver (run that first); a
program that does not parse is reported as one warning on its line.

Warnings:

- ``unused variable 'x'``: a ``let``/``const`` name that is never read.
  Assigning to a name is not reading it.  Names starting with ``_`` and
  function parameters are not reported.
- ``'x' shadows an outer name``: a declaration (``let``, ``const``, ``fn``,
  parameter or loop variable) that hides a name of an enclosing scope;
  ``'len' shadows a builtin`` when it hides a builtin.
- ``unreachable code``: a statement after ``return``, ``break`` or
  ``continue`` in the same body (reported once per body, at the first such
  statement).
- ``condition is always true`` / ``condition is always false``: an ``if``,
  ``elif`` or ``while`` condition that is a literal.  ``while true`` is not
  reported.
"""

from .builtins import BUILTIN_NAMES
from .errors import BrookError
from .nodes import (
    Assign,
    Binary,
    Block,
    Break,
    Call,
    Compare,
    Continue,
    ExprStmt,
    FnDecl,
    FnExpr,
    For,
    If,
    Index,
    IndexAssign,
    Let,
    ListLit,
    Literal,
    Logical,
    MapLit,
    Name,
    Return,
    Slice,
    Unary,
    While,
)
from .parser import parse
from .values import truthy


class _Decl:
    __slots__ = ("name", "line", "kind", "reads")

    def __init__(self, name, line, kind):
        self.name = name
        self.line = line
        self.kind = kind
        self.reads = 0


class Linter:
    def __init__(self):
        self.scopes = [{name: _Decl(name, 0, "builtin") for name in BUILTIN_NAMES}]
        self.warnings = []

    def warn(self, line, message):
        self.warnings.append((line, message))

    # ---- scopes ------------------------------------------------------------

    def push(self):
        self.scopes.append({})

    def pop(self):
        for decl in self.scopes.pop().values():
            if decl.kind == "variable" and decl.reads == 0 and not decl.name.startswith("_"):
                self.warn(decl.line, f"unused variable '{decl.name}'")

    def declare(self, name, line, kind):
        for scope in reversed(self.scopes[:-1]):
            if name in scope:
                if scope[name].kind == "builtin":
                    self.warn(line, f"'{name}' shadows a builtin")
                else:
                    self.warn(line, f"'{name}' shadows an outer name")
                break
        self.scopes[-1][name] = _Decl(name, line, kind)

    def read(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                scope[name].reads += 1
                return

    # ---- statements --------------------------------------------------------

    def body(self, stmts):
        for stmt in stmts:
            if isinstance(stmt, FnDecl):
                self.declare(stmt.name, stmt.line, "function")
        ended = False
        for stmt in stmts:
            if ended:
                self.warn(stmt.line, "unreachable code")
                ended = None
            self.stmt(stmt)
            if ended is False and isinstance(stmt, (Return, Break, Continue)):
                ended = True

    def block(self, stmts):
        self.push()
        self.body(stmts)
        self.pop()

    def condition(self, node, is_while):
        if isinstance(node, Literal):
            value = truthy(node.value)
            if not (is_while and node.value is True):
                self.warn(node.line, f"condition is always {'true' if value else 'false'}")
        self.expr(node)

    def stmt(self, node):
        if isinstance(node, Let):
            self.expr(node.value)
            self.declare(node.name, node.line, "variable")
        elif isinstance(node, Assign):
            self.expr(node.value)
            if node.op is not None:
                self.read(node.name)
        elif isinstance(node, IndexAssign):
            self.expr(node.target)
            self.expr(node.index)
            self.expr(node.value)
        elif isinstance(node, ExprStmt):
            self.expr(node.expr)
        elif isinstance(node, If):
            for cond, body in node.branches:
                self.condition(cond, False)
                self.block(body)
            if node.else_body is not None:
                self.block(node.else_body)
        elif isinstance(node, While):
            self.condition(node.cond, True)
            self.block(node.body)
        elif isinstance(node, For):
            self.expr(node.iterable)
            self.push()
            self.declare(node.var, node.line, "loop")
            self.body(node.body)
            self.pop()
        elif isinstance(node, Return):
            if node.value is not None:
                self.expr(node.value)
        elif isinstance(node, FnDecl):
            self.function(node.params, node.body, node.line)
        elif isinstance(node, Block):
            self.block(node.body)

    def function(self, params, body, line):
        self.push()
        for name in params:
            self.declare(name, line, "parameter")
        self.body(body)
        self.pop()

    # ---- expressions -----------------------------------------------------

    def expr(self, node):
        if isinstance(node, Name):
            self.read(node.name)
        elif isinstance(node, (Binary, Compare, Logical)):
            self.expr(node.left)
            self.expr(node.right)
        elif isinstance(node, Unary):
            self.expr(node.operand)
        elif isinstance(node, Call):
            self.expr(node.callee)
            for arg in node.args:
                self.expr(arg)
        elif isinstance(node, Index):
            self.expr(node.target)
            self.expr(node.index)
        elif isinstance(node, Slice):
            self.expr(node.target)
            for part in (node.start, node.stop):
                if part is not None:
                    self.expr(part)
        elif isinstance(node, ListLit):
            for item in node.items:
                self.expr(item)
        elif isinstance(node, MapLit):
            for key, value in node.pairs:
                self.expr(key)
                self.expr(value)
        elif isinstance(node, FnExpr):
            self.function(node.params, node.body, node.line)


def lint_program(program):
    linter = Linter()
    linter.push()
    linter.body(program.body)
    linter.pop()
    return sorted(linter.warnings)


def lint(source):
    try:
        program = parse(source)
    except BrookError as exc:
        return [(exc.line, exc.message)]
    return lint_program(program)
