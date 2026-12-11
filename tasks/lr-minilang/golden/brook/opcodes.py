"""Bytecode instructions (SPEC.md section 7)."""

from dataclasses import dataclass

CONST = "CONST"
LOAD = "LOAD"
STORE = "STORE"
DECLARE = "DECLARE"
POP = "POP"
DUP2 = "DUP2"
BINARY = "BINARY"
UNARY = "UNARY"
COMPARE = "COMPARE"
JUMP = "JUMP"
JUMP_IF_FALSE = "JUMP_IF_FALSE"
JUMP_IF_FALSE_KEEP = "JUMP_IF_FALSE_KEEP"
JUMP_IF_TRUE_KEEP = "JUMP_IF_TRUE_KEEP"
BUILD_LIST = "BUILD_LIST"
BUILD_MAP = "BUILD_MAP"
INDEX = "INDEX"
SET_INDEX = "SET_INDEX"
SLICE = "SLICE"
CALL = "CALL"
RETURN = "RETURN"
MAKE_FUNCTION = "MAKE_FUNCTION"
PUSH_SCOPE = "PUSH_SCOPE"
POP_SCOPE = "POP_SCOPE"
ITER_INIT = "ITER_INIT"
ITER_NEXT = "ITER_NEXT"
HALT = "HALT"

JUMPS = frozenset({JUMP, JUMP_IF_FALSE, JUMP_IF_FALSE_KEEP, JUMP_IF_TRUE_KEEP, ITER_NEXT})


@dataclass
class Instr:
    op: str
    arg: object = None
    line: int = 0


class Code:
    """A compiled function body (or the top-level program)."""

    def __init__(self, name, params=()):
        self.name = name
        self.params = list(params)
        self.instructions = []
        self.constants = []
        self._const_index = {}

    def add_const(self, value):
        if isinstance(value, Code):
            self.constants.append(value)
            return len(self.constants) - 1
        key = (type(value).__name__, repr(value))
        if key not in self._const_index:
            self._const_index[key] = len(self.constants)
            self.constants.append(value)
        return self._const_index[key]

    def __repr__(self):
        return f"<code {self.name} ({len(self.instructions)} instructions)>"
