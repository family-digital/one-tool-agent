"""Compile and run Brook source text."""

from .builtins import BUILTIN_NAMES
from .compiler import compile_program
from .errors import BrookError
from .folder import fold
from .parser import parse
from .resolver import resolve
from .vm import MAX_DEPTH, STEP_LIMIT, VM


def compile_source(source, optimize=True):
    program = parse(source)
    resolve(program, BUILTIN_NAMES)
    if optimize:
        fold(program)
    return compile_program(program)


def run_source(source, step_limit=STEP_LIMIT, max_depth=MAX_DEPTH, optimize=True):
    """Output lines of the program; an error ends the output with its report line."""
    out = []
    try:
        code = compile_source(source, optimize)
        VM(out, step_limit, max_depth).run(code)
    except BrookError as exc:
        out.append(exc.report())
    return out


def run_text(source, **kw):
    return " | ".join(run_source(source, **kw))
