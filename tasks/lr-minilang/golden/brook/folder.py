"""Constant folding (SPEC.md section 6).

Folding must never change what a program does: an expression is replaced by
its value only when evaluating it at run time would give that same value and
could not fail.  Anything that would raise is left for the VM, which reports
the error with its line.
"""

from .errors import BrookRuntimeError
from .nodes import (
    Assign,
    Binary,
    Block,
    Call,
    Compare,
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
    Return,
    Slice,
    Unary,
    While,
)
from .ops import binary, compare, unary
from .values import truthy

# Plain int arithmetic is done inline; everything else goes through ops.
INT_FAST = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
    "//": lambda a, b: a // b,
    "%": lambda a, b: a % b,
}


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def fold_binary(op, a, b):
    if _is_int(a) and _is_int(b) and op in INT_FAST:
        if op in ("//", "%") and b == 0:
            raise BrookRuntimeError("division by zero")
        return INT_FAST[op](a, b)
    return binary(op, a, b)


class Folder:
    def __init__(self):
        self.folded = 0

    def stmts(self, body):
        return [self.stmt(s) for s in body]

    def stmt(self, node):
        if isinstance(node, Let):
            node.value = self.expr(node.value)
        elif isinstance(node, Assign):
            node.value = self.expr(node.value)
        elif isinstance(node, IndexAssign):
            node.target = self.expr(node.target)
            node.index = self.expr(node.index)
            node.value = self.expr(node.value)
        elif isinstance(node, ExprStmt):
            node.expr = self.expr(node.expr)
        elif isinstance(node, If):
            node.branches = [(self.expr(c), self.stmts(b)) for c, b in node.branches]
            if node.else_body is not None:
                node.else_body = self.stmts(node.else_body)
        elif isinstance(node, While):
            node.cond = self.expr(node.cond)
            node.body = self.stmts(node.body)
        elif isinstance(node, For):
            node.iterable = self.expr(node.iterable)
            node.body = self.stmts(node.body)
        elif isinstance(node, Return):
            if node.value is not None:
                node.value = self.expr(node.value)
        elif isinstance(node, FnDecl):
            node.body = self.stmts(node.body)
        elif isinstance(node, Block):
            node.body = self.stmts(node.body)
        return node

    def expr(self, node):
        if isinstance(node, Binary):
            node.left = self.expr(node.left)
            node.right = self.expr(node.right)
            if isinstance(node.left, Literal) and isinstance(node.right, Literal):
                return self._try(node, lambda: fold_binary(node.op, node.left.value, node.right.value))
        elif isinstance(node, Compare):
            node.left = self.expr(node.left)
            node.right = self.expr(node.right)
            if isinstance(node.left, Literal) and isinstance(node.right, Literal):
                return self._try(node, lambda: compare(node.op, node.left.value, node.right.value))
        elif isinstance(node, Unary):
            node.operand = self.expr(node.operand)
            if isinstance(node.operand, Literal):
                return self._try(node, lambda: unary(node.op, node.operand.value))
        elif isinstance(node, Logical):
            node.left = self.expr(node.left)
            node.right = self.expr(node.right)
            if isinstance(node.left, Literal):
                keep_left = truthy(node.left.value) == (node.op == "or")
                self.folded += 1
                return node.left if keep_left else node.right
        elif isinstance(node, Call):
            node.callee = self.expr(node.callee)
            node.args = [self.expr(a) for a in node.args]
        elif isinstance(node, Index):
            node.target = self.expr(node.target)
            node.index = self.expr(node.index)
        elif isinstance(node, Slice):
            node.target = self.expr(node.target)
            node.start = None if node.start is None else self.expr(node.start)
            node.stop = None if node.stop is None else self.expr(node.stop)
        elif isinstance(node, ListLit):
            node.items = [self.expr(i) for i in node.items]
        elif isinstance(node, MapLit):
            node.pairs = [(self.expr(k), self.expr(v)) for k, v in node.pairs]
        elif isinstance(node, FnExpr):
            node.body = self.stmts(node.body)
        return node

    def _try(self, node, compute):
        try:
            value = compute()
        except BrookRuntimeError:
            return node
        self.folded += 1
        return Literal(node.line, value)


def fold(program):
    folder = Folder()
    program.body = folder.stmts(program.body)
    return program, folder.folded
