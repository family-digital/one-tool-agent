"""An interactive session: chunks of source run one after another and share
their top-level names, as at a prompt.

    s = Session()
    s.feed("let x = 2;")          # -> []
    s.feed("print(x * 21);")      # -> ['42']

Each chunk is checked and compiled on its own, with the names earlier chunks
declared already known.  A chunk that fails to compile changes nothing; a
chunk that fails while running keeps whatever it declared before the error.
The step limit applies to each chunk separately.  Names declared with
``const`` or ``fn`` in an earlier chunk are reported as constants when a later
chunk assigns to them.
"""

from .builtins import BUILTIN_NAMES
from .compiler import compile_program
from .errors import BrookError
from .folder import fold
from .parser import parse
from .resolver import CONST, VAR, resolve
from .vm import MAX_DEPTH, STEP_LIMIT, VM


class Session:
    def __init__(self, step_limit=STEP_LIMIT, max_depth=MAX_DEPTH, optimize=True):
        self.out = []
        self.vm = VM(self.out, step_limit, max_depth)
        self.optimize = optimize
        self.chunks = 0

    def known(self):
        env = self.vm.globals
        return {name: (CONST if name in env.consts else VAR) for name in env.vars}

    def feed(self, source):
        """Run one chunk; return the lines it printed (and its error line)."""
        start = len(self.out)
        self.chunks += 1
        try:
            program = parse(source)
            resolve(program, BUILTIN_NAMES, self.known())
            if self.optimize:
                fold(program)
            code = compile_program(program)
            self.vm.steps = 0
            self.vm.run(code)
        except BrookError as exc:
            self.out.append(exc.report())
        return self.out[start:]

    def names(self):
        """Top-level names declared so far, in declaration order."""
        return list(self.vm.globals.vars)

    def value(self, name):
        return self.vm.globals.lookup(name)
