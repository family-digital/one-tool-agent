"""Tokens to a syntax tree (SPEC.md section 3).

Precedence, loosest first::

    or < and < not < comparison < + - < * / // % < unary - < ** < call/index
"""

from .errors import ParseError
from .lexer import tokenize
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
    Program,
    Return,
    Slice,
    Unary,
    While,
)
from .tokens import ASSIGN_OPS, COMPARE_OPS


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    # ---- token helpers ---------------------------------------------------

    @property
    def current(self):
        return self.tokens[self.pos]

    @property
    def previous(self):
        return self.tokens[self.pos - 1]

    def advance(self):
        tok = self.current
        if tok.kind != "eof":
            self.pos += 1
        return tok

    def match_op(self, *ops):
        if self.current.is_op(*ops):
            self.advance()
            return True
        return False

    def match_keyword(self, *words):
        if self.current.is_keyword(*words):
            self.advance()
            return True
        return False

    def expect_op(self, op, what):
        if not self.current.is_op(op):
            raise ParseError(f"expected '{op}' {what}, found {self.current.describe()}", self.current.line)
        return self.advance()

    def expect_name(self, what):
        if self.current.kind != "name":
            raise ParseError(f"expected a name {what}, found {self.current.describe()}", self.current.line)
        return self.advance().value

    # ---- statements --------------------------------------------------------

    def program(self):
        body = []
        while self.current.kind != "eof":
            body.append(self.statement())
        return Program(1, body)

    def block(self, what):
        self.expect_op("{", what)
        body = []
        while not self.current.is_op("}"):
            if self.current.kind == "eof":
                raise ParseError("unclosed '{'", self.current.line)
            body.append(self.statement())
        self.advance()
        return body

    def statement(self):
        tok = self.current
        if tok.is_keyword("let", "const"):
            self.advance()
            name = self.expect_name(f"after '{tok.value}'")
            self.expect_op("=", f"after 'let {name}'")
            value = self.expression()
            self.expect_op(";", "after the declaration")
            return Let(tok.line, name, value, tok.value == "const")
        if tok.is_keyword("fn") and self.tokens[self.pos + 1].kind == "name":
            self.advance()
            name = self.advance().value
            params = self.params()
            return FnDecl(tok.line, name, params, self.block("before the function body"))
        if tok.is_keyword("if"):
            return self.if_statement()
        if tok.is_keyword("while"):
            self.advance()
            cond = self.expression()
            return While(tok.line, cond, self.block("after the while condition"))
        if tok.is_keyword("for"):
            self.advance()
            var = self.expect_name("after 'for'")
            if not self.match_keyword("in"):
                raise ParseError(f"expected 'in' after 'for {var}'", self.current.line)
            iterable = self.expression()
            return For(tok.line, var, iterable, self.block("after the for clause"))
        if tok.is_keyword("break", "continue"):
            self.advance()
            self.expect_op(";", f"after '{tok.value}'")
            return Break(tok.line) if tok.value == "break" else Continue(tok.line)
        if tok.is_keyword("return"):
            self.advance()
            value = None if self.current.is_op(";") else self.expression()
            self.expect_op(";", "after the return value")
            return Return(tok.line, value)
        if tok.is_op("{"):
            return Block(tok.line, self.block("to open a block"))
        return self.simple_statement()

    def if_statement(self):
        line = self.advance().line
        branches = [(self.expression(), self.block("after the if condition"))]
        else_body = None
        while True:
            if self.match_keyword("elif"):
                branches.append((self.expression(), self.block("after the elif condition")))
            elif self.match_keyword("else"):
                else_body = self.block("after 'else'")
                break
            else:
                break
        return If(line, branches, else_body)

    def simple_statement(self):
        line = self.current.line
        expr = self.expression()
        if self.current.kind == "op" and self.current.value in ASSIGN_OPS:
            op = ASSIGN_OPS[self.advance().value]
            value = self.expression()
            self.expect_op(";", "after the assignment")
            if isinstance(expr, Name):
                return Assign(line, expr.name, op, value)
            if isinstance(expr, Index):
                return IndexAssign(line, expr.target, expr.index, op, value)
            raise ParseError("can only assign to a name or an index", line)
        self.expect_op(";", "after the expression")
        return ExprStmt(line, expr)

    def params(self):
        self.expect_op("(", "before the parameters")
        names = []
        if not self.current.is_op(")"):
            while True:
                name = self.expect_name("for a parameter")
                if name in names:
                    raise ParseError(f"duplicate parameter '{name}'", self.previous.line)
                names.append(name)
                if not self.match_op(","):
                    break
        self.expect_op(")", "after the parameters")
        return names

    # ---- expressions -----------------------------------------------------

    def expression(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.match_keyword("or"):
            line = self.previous.line
            left = Logical(line, "or", left, self.and_expr())
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.match_keyword("and"):
            line = self.previous.line
            left = Logical(line, "and", left, self.not_expr())
        return left

    def not_expr(self):
        if self.match_keyword("not"):
            line = self.previous.line
            return Unary(line, "not", self.not_expr())
        return self.comparison()

    def comparison(self):
        left = self.additive()
        if self.current.kind == "op" and self.current.value in COMPARE_OPS:
            op = self.advance().value
            line = self.previous.line
            left = Compare(line, op, left, self.additive())
            if self.current.kind == "op" and self.current.value in COMPARE_OPS:
                raise ParseError("comparisons cannot be chained; use 'and'", self.current.line)
        return left

    def additive(self):
        left = self.term()
        while self.current.is_op("+", "-"):
            op = self.advance().value
            left = Binary(self.previous.line, op, left, self.term())
        return left

    def term(self):
        left = self.unary()
        while self.current.is_op("*", "/", "//", "%"):
            op = self.advance().value
            left = Binary(self.previous.line, op, left, self.unary())
        return left

    def unary(self):
        if self.match_op("-"):
            line = self.previous.line
            return Unary(line, "-", self.unary())
        return self.power()

    def power(self):
        base = self.postfix()
        if self.match_op("**"):
            line = self.previous.line
            return Binary(line, "**", base, self.unary())
        return base

    def postfix(self):
        expr = self.primary()
        while True:
            if self.match_op("("):
                line = self.previous.line
                args = []
                if not self.current.is_op(")"):
                    while True:
                        args.append(self.expression())
                        if not self.match_op(","):
                            break
                self.expect_op(")", "after the arguments")
                expr = Call(line, expr, args)
            elif self.match_op("["):
                line = self.previous.line
                start = None if self.current.is_op(":") else self.expression()
                if self.match_op(":"):
                    stop = None if self.current.is_op("]") else self.expression()
                    self.expect_op("]", "after the slice")
                    expr = Slice(line, expr, start, stop)
                else:
                    if start is None:
                        raise ParseError("empty index", line)
                    self.expect_op("]", "after the index")
                    expr = Index(line, expr, start)
            else:
                return expr

    def primary(self):
        tok = self.advance()
        if tok.kind in ("int", "float", "string"):
            return Literal(tok.line, tok.value)
        if tok.is_keyword("true", "false"):
            return Literal(tok.line, tok.value == "true")
        if tok.is_keyword("nil"):
            return Literal(tok.line, None)
        if tok.kind == "name":
            return Name(tok.line, tok.value)
        if tok.is_keyword("fn"):
            params = self.params()
            return FnExpr(tok.line, params, self.block("before the function body"))
        if tok.is_op("("):
            expr = self.expression()
            self.expect_op(")", "to close '('")
            return expr
        if tok.is_op("["):
            items = []
            if not self.current.is_op("]"):
                while True:
                    items.append(self.expression())
                    if not self.match_op(","):
                        break
                    if self.current.is_op("]"):
                        break
            self.expect_op("]", "to close the list")
            return ListLit(tok.line, items)
        if tok.is_op("{"):
            pairs = []
            if not self.current.is_op("}"):
                while True:
                    key = self.expression()
                    self.expect_op(":", "after a map key")
                    pairs.append((key, self.expression()))
                    if not self.match_op(","):
                        break
                    if self.current.is_op("}"):
                        break
            self.expect_op("}", "to close the map")
            return MapLit(tok.line, pairs)
        raise ParseError(f"expected an expression, found {tok.describe()}", tok.line)


def parse(source):
    return Parser(tokenize(source)).program()
