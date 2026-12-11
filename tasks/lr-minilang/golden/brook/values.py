"""Runtime values and the rules every operator follows (SPEC.md section 5).

Brook values map onto Python ones: nil -> None, booleans -> bool, integers ->
int, floats -> float, strings -> str, lists -> list, maps -> dict.
"""

import math

from .errors import BrookRuntimeError


class Function:
    __slots__ = ("code", "env", "name")

    def __init__(self, code, env, name):
        self.code = code
        self.env = env
        self.name = name


class Builtin:
    __slots__ = ("name", "fn", "min_args", "max_args")

    def __init__(self, name, fn, min_args, max_args):
        self.name = name
        self.fn = fn
        self.min_args = min_args
        self.max_args = max_args


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def type_name(v):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "map"
    if isinstance(v, (Function, Builtin)):
        return "function"
    return type(v).__name__


def truthy(v):
    if v is None or v is False:
        return False
    if v is True:
        return True
    if is_number(v):
        return v != 0
    if isinstance(v, (str, list, dict)):
        return len(v) > 0
    return True


def equals(a, b):
    if is_number(a) and is_number(b):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(equals(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return len(a) == len(b) and all(k in b and equals(a[k], b[k]) for k in a)
    if isinstance(a, (Function, Builtin)):
        return a is b
    return a == b


def format_float(x):
    if math.isnan(x):
        return "nan"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    return repr(x)


def _escape(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def to_str(v, nested=False):
    """How ``print`` and ``str`` show a value; strings inside containers are quoted."""
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return format_float(v)
    if isinstance(v, str):
        return _escape(v) if nested else v
    if isinstance(v, list):
        return "[" + ", ".join(to_str(x, True) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{to_str(k, True)}: {to_str(x, True)}" for k, x in v.items()) + "}"
    if isinstance(v, Function):
        return f"<fn {v.name}>"
    if isinstance(v, Builtin):
        return f"<builtin {v.name}>"
    return str(v)


def check_key(key, line=0):
    if key is None or isinstance(key, str) or (isinstance(key, int) and not isinstance(key, bool)):
        return key
    raise BrookRuntimeError(f"a {type_name(key)} cannot be a map key", line)
