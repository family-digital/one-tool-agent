"""Syntax tree back to source text, in a canonical layout.

``unparse(parse(src))`` is source that parses to the same tree (line numbers
aside).  Parentheses are written only where precedence needs them, and
statements are laid out one per line with four-space indentation.  Function
expressions are written on one line.
"""

import math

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

# Binding strength of each construct, loosest first (SPEC.md 3.2).
OR, AND, NOT, COMPARE, ADD, MUL, NEG, POW, POSTFIX, ATOM = range(1, 11)
BINARY_LEVEL = {"+": ADD, "-": ADD, "*": MUL, "/": MUL, "//": MUL, "%": MUL, "**": POW}
LOGICAL_LEVEL = {"or": OR, "and": AND}

ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\0": "\\0"}


def quote(s):
    out = []
    for ch in s:
        if ch in ESCAPES:
            out.append(ESCAPES[ch])
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append(f"\\u{{{ord(ch):x}}}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def literal_text(value):
    """Source text for a literal value and its binding strength."""
    if value is None:
        return "nil", ATOM
    if value is True:
        return "true", ATOM
    if value is False:
        return "false", ATOM
    if isinstance(value, int):
        return str(value), NEG if value < 0 else ATOM
    if isinstance(value, float):
        if math.isnan(value):
            return "(1e999 - 1e999)", ATOM
        if math.isinf(value):
            return ("1e999", ATOM) if value > 0 else ("-1e999", NEG)
        text = repr(value)
        return text, NEG if text.startswith("-") else ATOM
    if isinstance(value, str):
        return quote(value), ATOM
    raise ValueError(f"cannot write a literal {value!r}")


class Unparser:
    def __init__(self, indent="    "):
        self.indent = indent

    # ---- statements --------------------------------------------------------

    def lines(self, body, depth=0):
        out = []
        for stmt in body:
            out.extend(self.stmt(stmt, depth))
        return out

    def braced(self, head, body, depth):
        inner = self.lines(body, depth + 1)
        if not inner:
            return [f"{self.pad(depth)}{head} {{}}"]
        return [f"{self.pad(depth)}{head} {{", *inner, f"{self.pad(depth)}}}"]

    def pad(self, depth):
        return self.indent * depth

    def stmt(self, node, depth):
        p = self.pad(depth)
        if isinstance(node, Let):
            word = "const" if node.const else "let"
            return [f"{p}{word} {node.name} = {self.expr(node.value)};"]
        if isinstance(node, Assign):
            return [f"{p}{node.name} {(node.op or '')}= {self.expr(node.value)};"]
        if isinstance(node, IndexAssign):
            target = self.operand(node.target, POSTFIX)
            return [f"{p}{target}[{self.expr(node.index)}] {(node.op or '')}= {self.expr(node.value)};"]
        if isinstance(node, ExprStmt):
            text = self.expr(node.expr)
            if text.startswith("{"):
                text = f"({text})"
            return [f"{p}{text};"]
        if isinstance(node, If):
            out = []
            for i, (cond, body) in enumerate(node.branches):
                part = self.braced(("if " if i == 0 else "elif ") + self.expr(cond), body, depth)
                if out:
                    out[-1] = out[-1] + " " + part[0].lstrip()
                    out.extend(part[1:])
                else:
                    out.extend(part)
            if node.else_body is not None:
                part = self.braced("else", node.else_body, depth)
                out[-1] = out[-1] + " " + part[0].lstrip()
                out.extend(part[1:])
            return out
        if isinstance(node, While):
            return self.braced(f"while {self.expr(node.cond)}", node.body, depth)
        if isinstance(node, For):
            return self.braced(f"for {node.var} in {self.expr(node.iterable)}", node.body, depth)
        if isinstance(node, Break):
            return [f"{p}break;"]
        if isinstance(node, Continue):
            return [f"{p}continue;"]
        if isinstance(node, Return):
            if node.value is None:
                return [f"{p}return;"]
            return [f"{p}return {self.expr(node.value)};"]
        if isinstance(node, FnDecl):
            return self.braced(f"fn {node.name}({', '.join(node.params)})", node.body, depth)
        if isinstance(node, Block):
            inner = self.lines(node.body, depth + 1)
            return [f"{p}{{", *inner, f"{p}}}"] if inner else [f"{p}{{}}"]
        raise ValueError(f"cannot write a {type(node).__name__} statement")

    # ---- expressions -----------------------------------------------------

    def expr(self, node):
        return self.text(node)[0]

    def operand(self, node, minimum):
        text, level = self.text(node)
        return text if level >= minimum else f"({text})"

    def text(self, node):
        """(source text, binding strength) of an expression."""
        if isinstance(node, Literal):
            return literal_text(node.value)
        if isinstance(node, Name):
            return node.name, ATOM
        if isinstance(node, Unary):
            if node.op == "not":
                return "not " + self.operand(node.operand, NOT), NOT
            return "-" + self.operand(node.operand, NEG), NEG
        if isinstance(node, Binary):
            level = BINARY_LEVEL[node.op]
            if node.op == "**":
                left = self.operand(node.left, POSTFIX)
                right = self.operand(node.right, NEG)
            else:
                left = self.operand(node.left, level)
                right = self.operand(node.right, level + 1)
            return f"{left} {node.op} {right}", level
        if isinstance(node, Compare):
            left = self.operand(node.left, ADD)
            right = self.operand(node.right, ADD)
            return f"{left} {node.op} {right}", COMPARE
        if isinstance(node, Logical):
            level = LOGICAL_LEVEL[node.op]
            left = self.operand(node.left, level)
            right = self.operand(node.right, level + 1)
            return f"{left} {node.op} {right}", level
        if isinstance(node, Call):
            args = ", ".join(self.expr(a) for a in node.args)
            return f"{self.operand(node.callee, POSTFIX)}({args})", POSTFIX
        if isinstance(node, Index):
            return f"{self.operand(node.target, POSTFIX)}[{self.expr(node.index)}]", POSTFIX
        if isinstance(node, Slice):
            start = "" if node.start is None else self.expr(node.start)
            stop = "" if node.stop is None else self.expr(node.stop)
            return f"{self.operand(node.target, POSTFIX)}[{start}:{stop}]", POSTFIX
        if isinstance(node, ListLit):
            return "[" + ", ".join(self.expr(i) for i in node.items) + "]", ATOM
        if isinstance(node, MapLit):
            pairs = ", ".join(f"{self.expr(k)}: {self.expr(v)}" for k, v in node.pairs)
            return "{" + pairs + "}", ATOM
        if isinstance(node, FnExpr):
            body = " ".join(line.strip() for line in self.lines(node.body))
            inner = f" {body} " if body else ""
            return f"fn ({', '.join(node.params)}) {{{inner}}}", ATOM
        raise ValueError(f"cannot write a {type(node).__name__} expression")


def unparse(program):
    """Canonical source text of a parsed program, ending with a newline."""
    lines = Unparser().lines(program.body)
    return "\n".join(lines) + "\n" if lines else ""


def unparse_expr(node):
    return Unparser().expr(node)
