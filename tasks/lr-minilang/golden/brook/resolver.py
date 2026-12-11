"""Static checks on the syntax tree (SPEC.md section 4).

Names must be declared before they are used (``fn`` declarations are hoisted
to the top of their block), may not be declared twice in one scope, and
constants, functions and builtins may not be assigned to.  ``break`` and
``continue`` need a loop, ``return`` needs a function.
"""

from .errors import CompileError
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

VAR, CONST, FUNC, BUILTIN = "variable", "constant", "function", "builtin"


class Scope:
    def __init__(self, parent=None, function=False):
        self.parent = parent
        self.names = {}
        self.function = function

    def find(self, name):
        scope = self
        while scope is not None:
            if name in scope.names:
                return scope.names[name]
            scope = scope.parent
        return None


class Resolver:
    def __init__(self, builtin_names):
        self.scope = Scope()
        for name in builtin_names:
            self.scope.names[name] = BUILTIN
        self.scope = Scope(self.scope)
        self.loop_depth = 0
        self.function_depth = 0

    def declare(self, name, kind, line):
        if name in self.scope.names:
            raise CompileError(f"'{name}' is already declared in this scope", line)
        self.scope.names[name] = kind

    def push(self, function=False):
        self.scope = Scope(self.scope, function)

    def pop(self):
        self.scope = self.scope.parent

    # ---- statements --------------------------------------------------------

    def body(self, stmts):
        for stmt in stmts:
            if isinstance(stmt, FnDecl):
                self.declare(stmt.name, FUNC, stmt.line)
        for stmt in stmts:
            self.stmt(stmt)

    def stmt(self, node):
        if isinstance(node, Let):
            self.expr(node.value)
            self.declare(node.name, CONST if node.const else VAR, node.line)
        elif isinstance(node, Assign):
            self.check_assignable(node.name, node.line)
            self.expr(node.value)
        elif isinstance(node, IndexAssign):
            self.expr(node.target)
            self.expr(node.index)
            self.expr(node.value)
        elif isinstance(node, ExprStmt):
            self.expr(node.expr)
        elif isinstance(node, If):
            for cond, body in node.branches:
                self.expr(cond)
                self.block(body)
            if node.else_body is not None:
                self.block(node.else_body)
        elif isinstance(node, While):
            self.expr(node.cond)
            self.loop_depth += 1
            self.block(node.body)
            self.loop_depth -= 1
        elif isinstance(node, For):
            self.expr(node.iterable)
            self.loop_depth += 1
            self.push()
            self.declare(node.var, VAR, node.line)
            self.body(node.body)
            self.pop()
            self.loop_depth -= 1
        elif isinstance(node, (Break, Continue)):
            if self.loop_depth == 0:
                word = "break" if isinstance(node, Break) else "continue"
                raise CompileError(f"'{word}' outside a loop", node.line)
        elif isinstance(node, Return):
            if self.function_depth == 0:
                raise CompileError("'return' outside a function", node.line)
            if node.value is not None:
                self.expr(node.value)
        elif isinstance(node, FnDecl):
            self.function(node.params, node.body)
        elif isinstance(node, Block):
            self.block(node.body)
        else:
            raise CompileError(f"unknown statement {type(node).__name__}", node.line)

    def block(self, stmts):
        self.push()
        self.body(stmts)
        self.pop()

    def function(self, params, body):
        saved_loops = self.loop_depth
        self.loop_depth = 0
        self.function_depth += 1
        self.push(function=True)
        for name in params:
            self.declare(name, VAR, 0)
        self.body(body)
        self.pop()
        self.function_depth -= 1
        self.loop_depth = saved_loops

    def check_assignable(self, name, line):
        kind = self.scope.find(name)
        if kind is None:
            raise CompileError(f"undefined variable '{name}'", line)
        if kind != VAR:
            raise CompileError(f"cannot assign to {kind} '{name}'", line)

    # ---- expressions -----------------------------------------------------

    def expr(self, node):
        if isinstance(node, Literal):
            return
        if isinstance(node, Name):
            if self.scope.find(node.name) is None:
                raise CompileError(f"undefined variable '{node.name}'", node.line)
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
            self.function(node.params, node.body)
        else:
            raise CompileError(f"unknown expression {type(node).__name__}", node.line)


def resolve(program, builtin_names, known=None):
    """Check ``program``; ``known`` maps names already declared at top level to their kind."""
    r = Resolver(builtin_names)
    for name, kind in (known or {}).items():
        r.scope.names[name] = kind
    r.body(program.body)
    return program
