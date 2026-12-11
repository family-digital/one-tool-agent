"""Source text to tokens (SPEC.md section 2)."""

from .errors import LexError
from .tokens import KEYWORDS, OPERATORS, Token

SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "0": "\0"}
HEX_DIGITS = "0123456789abcdefABCDEF"


class Lexer:
    def __init__(self, source):
        self.src = source
        self.pos = 0
        self.line = 1
        self.line_start = 0

    def peek(self, offset=0):
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def advance(self):
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.line_start = self.pos
        return ch

    def col(self):
        return self.pos - self.line_start + 1

    def skip_space_and_comments(self):
        while self.pos < len(self.src):
            ch = self.peek()
            if ch in " \t\r\n":
                self.advance()
                continue
            if ch == "#":
                end = self.src.find("\n", self.pos)
                self.pos = len(self.src) if end == -1 else end
                continue
            break

    def tokens(self):
        out = []
        while True:
            self.skip_space_and_comments()
            if self.pos >= len(self.src):
                out.append(Token("eof", None, self.line, self.col()))
                return out
            out.append(self.next_token())

    def next_token(self):
        ch = self.peek()
        line, col = self.line, self.col()
        if ch.isdigit():
            return self.number(line, col)
        if ch.isalpha() or ch == "_":
            start = self.pos
            while self.peek() and (self.peek().isalnum() or self.peek() == "_"):
                self.advance()
            word = self.src[start:self.pos]
            return Token("keyword" if word in KEYWORDS else "name", word, line, col)
        if ch == '"':
            return self.string(line, col)
        for op in OPERATORS:
            if self.src.startswith(op, self.pos):
                for _ in op:
                    self.advance()
                return Token("op", op, line, col)
        raise LexError(f"unexpected character {ch!r}", line)

    def number(self, line, col):
        start = self.pos
        if self.peek() == "0" and self.peek(1) in ("x", "X"):
            self.advance()
            self.advance()
            digits_start = self.pos
            while self.peek() and (self.peek() in HEX_DIGITS or self.peek() == "_"):
                self.advance()
            digits = self.src[digits_start:self.pos].replace("_", "")
            if not digits:
                raise LexError("hex literal without digits", line)
            return Token("int", int(digits, 16), line, col)
        while self.peek().isdigit() or self.peek() == "_":
            self.advance()
        is_float = False
        if self.peek() == "." and self.peek(1).isdigit():
            is_float = True
            self.advance()
            while self.peek().isdigit() or self.peek() == "_":
                self.advance()
        if self.peek() in ("e", "E") and (self.peek(1).isdigit() or (self.peek(1) in "+-" and self.peek(2).isdigit())):
            is_float = True
            self.advance()
            if self.peek() in "+-":
                self.advance()
            while self.peek().isdigit():
                self.advance()
        raw = self.src[start:self.pos]
        if raw.endswith("_") or "__" in raw or "_." in raw or "._" in raw:
            raise LexError(f"misplaced underscore in number {raw!r}", line)
        text = raw.replace("_", "")
        return Token("float" if is_float else "int", float(text) if is_float else int(text), line, col)

    def string(self, line, col):
        self.advance()
        chars = []
        while True:
            if self.pos >= len(self.src):
                raise LexError("unterminated string", line)
            ch = self.advance()
            if ch == '"':
                return Token("string", "".join(chars), line, col)
            if ch == "\n":
                raise LexError("newline in string literal", line)
            if ch != "\\":
                chars.append(ch)
                continue
            if self.pos >= len(self.src):
                raise LexError("unterminated string", line)
            esc = self.advance()
            if esc in SIMPLE_ESCAPES:
                chars.append(SIMPLE_ESCAPES[esc])
            elif esc == "u":
                chars.append(self.unicode_escape(line))
            else:
                raise LexError(f"unknown escape \\{esc}", line)

    def unicode_escape(self, line):
        if self.peek() != "{":
            raise LexError("expected '{' after \\u", line)
        self.advance()
        start = self.pos
        while self.peek() and self.peek() != "}":
            self.advance()
        if self.peek() != "}":
            raise LexError("unterminated \\u{...} escape", line)
        digits = self.src[start:self.pos]
        self.advance()
        try:
            code = int(digits, 16)
            return chr(code)
        except (ValueError, OverflowError):
            raise LexError(f"invalid \\u escape {digits!r}", line) from None


def tokenize(source):
    return Lexer(source).tokens()
