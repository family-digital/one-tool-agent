"""Token kinds, keywords and operators."""

from dataclasses import dataclass

KEYWORDS = frozenset({
    "let", "const", "fn", "return", "if", "elif", "else", "while", "for", "in",
    "break", "continue", "true", "false", "nil", "and", "or", "not",
})

# Longest first: the lexer takes the first operator the source starts with.
OPERATORS = (
    "**=", "//=",
    "==", "!=", "<=", ">=", "**", "//", "+=", "-=", "*=", "/=", "%=",
    "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", "[", "]", "{", "}", ",", ";", ":",
)

ASSIGN_OPS = {"=": None, "+=": "+", "-=": "-", "*=": "*", "/=": "/", "//=": "//", "%=": "%", "**=": "**"}
COMPARE_OPS = ("==", "!=", "<", "<=", ">", ">=")


@dataclass(frozen=True)
class Token:
    kind: str  # int, float, string, name, keyword, op, eof
    value: object
    line: int
    col: int

    def is_op(self, *ops):
        return self.kind == "op" and self.value in ops

    def is_keyword(self, *words):
        return self.kind == "keyword" and self.value in words

    def describe(self):
        if self.kind == "eof":
            return "end of input"
        if self.kind == "string":
            return "a string"
        return repr(self.value) if self.kind in ("op", "keyword") else f"{self.kind} {self.value!r}"
