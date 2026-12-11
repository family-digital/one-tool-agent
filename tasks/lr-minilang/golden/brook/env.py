"""Runtime scopes."""

from .errors import BrookRuntimeError


class Env:
    __slots__ = ("vars", "consts", "parent")

    def __init__(self, parent=None):
        self.vars = {}
        self.consts = set()
        self.parent = parent

    def declare(self, name, value, const=False, line=0):
        if name in self.vars:
            raise BrookRuntimeError(f"'{name}' is already declared in this scope", line)
        self.vars[name] = value
        if const:
            self.consts.add(name)

    def lookup(self, name, line=0):
        env = self
        while env is not None:
            if name in env.vars:
                return env.vars[name]
            env = env.parent
        raise BrookRuntimeError(f"undefined variable '{name}'", line)

    def assign(self, name, value, line=0):
        env = self
        while env is not None:
            if name in env.vars:
                if name in env.consts:
                    raise BrookRuntimeError(f"cannot assign to constant '{name}'", line)
                env.vars[name] = value
                return
            env = env.parent
        raise BrookRuntimeError(f"undefined variable '{name}'", line)

    def depth(self):
        n = 0
        env = self
        while env is not None:
            n += 1
            env = env.parent
        return n
