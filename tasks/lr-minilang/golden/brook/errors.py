"""Errors.  Every Brook error carries the source line it refers to."""


class BrookError(Exception):
    kind = "error"

    def __init__(self, message, line=0):
        super().__init__(message)
        self.message = message
        self.line = line

    def report(self):
        """The line the driver prints: ``error: <message> (line N)``."""
        return f"error: {self.message} (line {self.line})"


class LexError(BrookError):
    kind = "lex"


class ParseError(BrookError):
    kind = "parse"


class CompileError(BrookError):
    kind = "compile"


class BrookRuntimeError(BrookError):
    kind = "runtime"
