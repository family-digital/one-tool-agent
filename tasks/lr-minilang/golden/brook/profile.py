"""Count what a program does while it runs.

``profile_source(source)`` runs a program like ``driver.run_source`` and
returns a ``Profile`` with:

- ``output``: the output lines (with the error line, if any);
- ``steps``: instructions executed;
- ``ops``: ``{opcode: times executed}``, sorted by opcode name;
- ``lines``: ``{source line: instructions executed}``, sorted by line;
- ``calls``: ``{function name: calls}`` for user functions and builtins;
- ``max_stack``: the deepest the value stack got;
- ``max_frames``: the most call frames active at once.
"""

from dataclasses import dataclass, field

from . import opcodes as op
from .driver import compile_source
from .errors import BrookError
from .values import Builtin, Function
from .vm import MAX_DEPTH, STEP_LIMIT, VM


@dataclass
class Profile:
    output: list = field(default_factory=list)
    steps: int = 0
    ops: dict = field(default_factory=dict)
    lines: dict = field(default_factory=dict)
    calls: dict = field(default_factory=dict)
    max_stack: int = 0
    max_frames: int = 0


class ProfilingVM(VM):
    def __init__(self, profile, **kw):
        super().__init__(profile.output, **kw)
        self.profile = profile

    def execute(self, ins, frame, frames, stack):
        p = self.profile
        p.ops[ins.op] = p.ops.get(ins.op, 0) + 1
        p.lines[ins.line] = p.lines.get(ins.line, 0) + 1
        if ins.op == op.CALL:
            callee = stack[len(stack) - ins.arg - 1]
            if isinstance(callee, (Function, Builtin)):
                p.calls[callee.name] = p.calls.get(callee.name, 0) + 1
        super().execute(ins, frame, frames, stack)
        p.max_stack = max(p.max_stack, len(stack))
        p.max_frames = max(p.max_frames, len(frames))


def profile_source(source, step_limit=STEP_LIMIT, max_depth=MAX_DEPTH, optimize=True):
    profile = Profile()
    vm = None
    try:
        code = compile_source(source, optimize)
        vm = ProfilingVM(profile, step_limit=step_limit, max_depth=max_depth)
        vm.run(code)
    except BrookError as exc:
        profile.output.append(exc.report())
    if vm is not None:
        profile.steps = vm.steps
    profile.ops = dict(sorted(profile.ops.items()))
    profile.lines = dict(sorted(profile.lines.items()))
    profile.calls = dict(sorted(profile.calls.items()))
    return profile


def hottest_lines(profile, n=3):
    """The ``n`` source lines that ran the most instructions, busiest first."""
    ranked = sorted(profile.lines.items(), key=lambda item: (-item[1], item[0]))
    return [line for line, _ in ranked[:n]]
