"""The stack machine (SPEC.md section 7)."""

from . import opcodes as op
from .builtins import make_builtins
from .env import Env
from .errors import BrookRuntimeError
from .ops import binary, compare, unary
from .sequences import index_value, make_iterator, set_index, slice_value
from .values import Builtin, Function, check_key, truthy, type_name

STEP_LIMIT = 200_000
MAX_DEPTH = 200


class Frame:
    __slots__ = ("code", "ip", "env", "base")

    def __init__(self, code, env, base):
        self.code = code
        self.ip = 0
        self.env = env
        self.base = base


class VM:
    def __init__(self, out=None, step_limit=STEP_LIMIT, max_depth=MAX_DEPTH):
        self.out = [] if out is None else out
        self.step_limit = step_limit
        self.max_depth = max_depth
        self.builtins = Env()
        for name, b in make_builtins(self.out).items():
            self.builtins.declare(name, b, const=True)
        self.globals = Env(self.builtins)
        self.steps = 0

    def run(self, code):
        stack = []
        frames = [Frame(code, self.globals, 0)]
        while True:
            frame = frames[-1]
            ins = frame.code.instructions[frame.ip]
            frame.ip += 1
            self.steps += 1
            if self.steps > self.step_limit:
                raise BrookRuntimeError("step limit exceeded", ins.line)
            try:
                if ins.op == op.HALT:
                    return stack
                self.execute(ins, frame, frames, stack)
            except BrookRuntimeError as exc:
                if not exc.line:
                    exc.line = ins.line
                raise

    def execute(self, ins, frame, frames, stack):
        code = frame.code
        name = ins.op
        if name == op.CONST:
            stack.append(code.constants[ins.arg])
        elif name == op.LOAD:
            stack.append(frame.env.lookup(ins.arg, ins.line))
        elif name == op.STORE:
            frame.env.assign(ins.arg, stack.pop(), ins.line)
        elif name == op.DECLARE:
            var, const = ins.arg
            frame.env.declare(var, stack.pop(), const, ins.line)
        elif name == op.POP:
            stack.pop()
        elif name == op.DUP2:
            stack.extend(stack[-2:])
        elif name == op.BINARY:
            b = stack.pop()
            a = stack.pop()
            stack.append(binary(ins.arg, a, b))
        elif name == op.UNARY:
            stack.append(unary(ins.arg, stack.pop()))
        elif name == op.COMPARE:
            b = stack.pop()
            a = stack.pop()
            stack.append(compare(ins.arg, a, b))
        elif name == op.JUMP:
            frame.ip = ins.arg
        elif name == op.JUMP_IF_FALSE:
            if not truthy(stack.pop()):
                frame.ip = ins.arg
        elif name == op.JUMP_IF_FALSE_KEEP:
            if not truthy(stack[-1]):
                frame.ip = ins.arg
        elif name == op.JUMP_IF_TRUE_KEEP:
            if truthy(stack[-1]):
                frame.ip = ins.arg
        elif name == op.BUILD_LIST:
            n = ins.arg
            items = stack[len(stack) - n:]
            del stack[len(stack) - n:]
            stack.append(items)
        elif name == op.BUILD_MAP:
            n = ins.arg
            flat = stack[len(stack) - 2 * n:]
            del stack[len(stack) - 2 * n:]
            result = {}
            for i in range(0, len(flat), 2):
                result[check_key(flat[i], ins.line)] = flat[i + 1]
            stack.append(result)
        elif name == op.INDEX:
            i = stack.pop()
            stack.append(index_value(stack.pop(), i))
        elif name == op.SET_INDEX:
            value = stack.pop()
            i = stack.pop()
            set_index(stack.pop(), i, value)
        elif name == op.SLICE:
            stop = stack.pop()
            start = stack.pop()
            stack.append(slice_value(stack.pop(), start, stop))
        elif name == op.CALL:
            self.call(ins, frames, stack)
        elif name == op.RETURN:
            value = stack.pop()
            frames.pop()
            del stack[frame.base:]
            stack.append(value)
        elif name == op.MAKE_FUNCTION:
            fn_code = code.constants[ins.arg]
            stack.append(Function(fn_code, frame.env, fn_code.name))
        elif name == op.PUSH_SCOPE:
            frame.env = Env(frame.env)
        elif name == op.POP_SCOPE:
            frame.env = frame.env.parent
        elif name == op.ITER_INIT:
            stack.append(make_iterator(stack.pop()))
        elif name == op.ITER_NEXT:
            try:
                stack.append(next(stack[-1]))
            except StopIteration:
                stack.pop()
                frame.ip = ins.arg
        else:
            raise BrookRuntimeError(f"unknown instruction {name}", ins.line)

    def call(self, ins, frames, stack):
        argc = ins.arg
        args = stack[len(stack) - argc:]
        del stack[len(stack) - argc:]
        callee = stack.pop()
        if isinstance(callee, Builtin):
            if argc < callee.min_args or (callee.max_args is not None and argc > callee.max_args):
                raise BrookRuntimeError(f"{callee.name}() got {argc} argument(s)", ins.line)
            stack.append(callee.fn(*args))
            return
        if not isinstance(callee, Function):
            raise BrookRuntimeError(f"a {type_name(callee)} is not callable", ins.line)
        params = callee.code.params
        if argc != len(params):
            raise BrookRuntimeError(f"{callee.name}() takes {len(params)} argument(s), got {argc}", ins.line)
        if len(frames) >= self.max_depth:
            raise BrookRuntimeError("stack overflow", ins.line)
        env = Env(callee.env)
        for pname, value in zip(params, args):
            env.declare(pname, value)
        frames.append(Frame(callee.code, env, len(stack)))
