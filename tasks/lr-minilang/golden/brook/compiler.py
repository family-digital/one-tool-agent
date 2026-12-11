"""Syntax tree to bytecode (SPEC.md section 7).

Scopes: every block runs in a scope of its own (PUSH_SCOPE/POP_SCOPE).  A
``for`` loop opens a fresh scope for each iteration, so a closure made in the
body sees that iteration's value of the loop variable.  ``break`` and
``continue`` close the scopes opened inside the loop before they jump.
"""

from dataclasses import dataclass, field

from . import opcodes as op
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
from .opcodes import Code, Instr


@dataclass
class Loop:
    scope_depth: int
    continue_depth: int
    breaks: list = field(default_factory=list)
    continues: list = field(default_factory=list)


class FunctionCompiler:
    def __init__(self, name, params=()):
        self.code = Code(name, params)
        self.scope_depth = 0
        self.loops = []

    # ---- emitting ----------------------------------------------------------

    def emit(self, opname, arg=None, line=0):
        self.code.instructions.append(Instr(opname, arg, line))
        return len(self.code.instructions) - 1

    def here(self):
        return len(self.code.instructions)

    def patch(self, index, target=None):
        self.code.instructions[index].arg = self.here() if target is None else target

    def push_scope(self, line):
        self.emit(op.PUSH_SCOPE, None, line)
        self.scope_depth += 1

    def pop_scope(self, line):
        self.emit(op.POP_SCOPE, None, line)
        self.scope_depth -= 1

    def close_scopes_to(self, depth, line):
        """Emit POP_SCOPEs down to ``depth`` without changing the compile-time depth."""
        for _ in range(self.scope_depth - depth):
            self.emit(op.POP_SCOPE, None, line)

    # ---- statements --------------------------------------------------------

    def body(self, stmts):
        for stmt in stmts:
            if isinstance(stmt, FnDecl):
                self.function(stmt.name, stmt.params, stmt.body, stmt.line)
                self.emit(op.DECLARE, (stmt.name, True), stmt.line)
        for stmt in stmts:
            if not isinstance(stmt, FnDecl):
                self.stmt(stmt)

    def block(self, stmts, line):
        self.push_scope(line)
        self.body(stmts)
        self.pop_scope(line)

    def stmt(self, node):
        method = getattr(self, "stmt_" + type(node).__name__, None)
        if method is None:
            raise CompileError(f"cannot compile {type(node).__name__}", node.line)
        method(node)

    def stmt_Let(self, node):
        self.expr(node.value)
        self.emit(op.DECLARE, (node.name, node.const), node.line)

    def stmt_Assign(self, node):
        if node.op is not None:
            self.emit(op.LOAD, node.name, node.line)
            self.expr(node.value)
            self.emit(op.BINARY, node.op, node.line)
        else:
            self.expr(node.value)
        self.emit(op.STORE, node.name, node.line)

    def stmt_IndexAssign(self, node):
        self.expr(node.target)
        self.expr(node.index)
        if node.op is not None:
            self.emit(op.DUP2, None, node.line)
            self.emit(op.INDEX, None, node.line)
            self.expr(node.value)
            self.emit(op.BINARY, node.op, node.line)
        else:
            self.expr(node.value)
        self.emit(op.SET_INDEX, None, node.line)

    def stmt_ExprStmt(self, node):
        self.expr(node.expr)
        self.emit(op.POP, None, node.line)

    def stmt_Block(self, node):
        self.block(node.body, node.line)

    def stmt_If(self, node):
        ends = []
        for cond, body in node.branches:
            self.expr(cond)
            skip = self.emit(op.JUMP_IF_FALSE, None, node.line)
            self.block(body, node.line)
            ends.append(self.emit(op.JUMP, None, node.line))
            self.patch(skip)
        if node.else_body is not None:
            self.block(node.else_body, node.line)
        for j in ends:
            self.patch(j)

    def stmt_While(self, node):
        start = self.here()
        self.expr(node.cond)
        exit_jump = self.emit(op.JUMP_IF_FALSE, None, node.line)
        loop = Loop(self.scope_depth, self.scope_depth)
        self.loops.append(loop)
        self.block(node.body, node.line)
        self.loops.pop()
        self.emit(op.JUMP, start, node.line)
        end = self.here()
        self.patch(exit_jump, end)
        for j in loop.breaks:
            self.patch(j, end)
        for j in loop.continues:
            self.patch(j, start)

    def stmt_For(self, node):
        self.expr(node.iterable)
        self.emit(op.ITER_INIT, None, node.line)
        start = self.here()
        next_jump = self.emit(op.ITER_NEXT, None, node.line)
        loop = Loop(self.scope_depth, self.scope_depth + 1)
        self.loops.append(loop)
        self.push_scope(node.line)
        self.emit(op.DECLARE, (node.var, False), node.line)
        self.body(node.body)
        continue_target = self.here()
        self.pop_scope(node.line)
        self.loops.pop()
        self.emit(op.JUMP, start, node.line)
        break_target = self.here()
        self.emit(op.POP, None, node.line)
        self.patch(next_jump)
        for j in loop.breaks:
            self.patch(j, break_target)
        for j in loop.continues:
            self.patch(j, continue_target)

    def stmt_Break(self, node):
        loop = self.loops[-1]
        self.close_scopes_to(loop.scope_depth, node.line)
        loop.breaks.append(self.emit(op.JUMP, None, node.line))

    def stmt_Continue(self, node):
        loop = self.loops[-1]
        self.close_scopes_to(loop.continue_depth, node.line)
        loop.continues.append(self.emit(op.JUMP, None, node.line))

    def stmt_Return(self, node):
        if node.value is None:
            self.emit(op.CONST, self.code.add_const(None), node.line)
        else:
            self.expr(node.value)
        self.emit(op.RETURN, None, node.line)

    # ---- expressions -----------------------------------------------------

    def expr(self, node):
        method = getattr(self, "expr_" + type(node).__name__, None)
        if method is None:
            raise CompileError(f"cannot compile {type(node).__name__}", node.line)
        method(node)

    def expr_Literal(self, node):
        self.emit(op.CONST, self.code.add_const(node.value), node.line)

    def expr_Name(self, node):
        self.emit(op.LOAD, node.name, node.line)

    def expr_Unary(self, node):
        self.expr(node.operand)
        self.emit(op.UNARY, node.op, node.line)

    def expr_Binary(self, node):
        self.expr(node.left)
        self.expr(node.right)
        self.emit(op.BINARY, node.op, node.line)

    def expr_Compare(self, node):
        self.expr(node.left)
        self.expr(node.right)
        self.emit(op.COMPARE, node.op, node.line)

    def expr_Logical(self, node):
        self.expr(node.left)
        kind = op.JUMP_IF_FALSE_KEEP if node.op == "and" else op.JUMP_IF_TRUE_KEEP
        jump = self.emit(kind, None, node.line)
        self.emit(op.POP, None, node.line)
        self.expr(node.right)
        self.patch(jump)

    def expr_Call(self, node):
        self.expr(node.callee)
        for arg in node.args:
            self.expr(arg)
        self.emit(op.CALL, len(node.args), node.line)

    def expr_Index(self, node):
        self.expr(node.target)
        self.expr(node.index)
        self.emit(op.INDEX, None, node.line)

    def expr_Slice(self, node):
        self.expr(node.target)
        for part in (node.start, node.stop):
            if part is None:
                self.emit(op.CONST, self.code.add_const(None), node.line)
            else:
                self.expr(part)
        self.emit(op.SLICE, None, node.line)

    def expr_ListLit(self, node):
        for item in node.items:
            self.expr(item)
        self.emit(op.BUILD_LIST, len(node.items), node.line)

    def expr_MapLit(self, node):
        for key, value in node.pairs:
            self.expr(key)
            self.expr(value)
        self.emit(op.BUILD_MAP, len(node.pairs), node.line)

    def expr_FnExpr(self, node):
        self.function(node.name, node.params, node.body, node.line)

    def function(self, name, params, body, line):
        sub = FunctionCompiler(name, params)
        sub.body(body)
        sub.emit(op.CONST, sub.code.add_const(None), line)
        sub.emit(op.RETURN, None, line)
        self.emit(op.MAKE_FUNCTION, self.code.add_const(sub.code), line)


def compile_program(program):
    fc = FunctionCompiler("<program>")
    fc.body(program.body)
    fc.emit(op.HALT, None, 0)
    return fc.code
