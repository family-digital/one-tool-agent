"""Built-in functions (SPEC.md section 8)."""

import math
import re
from decimal import ROUND_HALF_UP, Decimal

from .errors import BrookRuntimeError
from .fmt import format_text
from .values import Builtin, equals, is_number, to_str, type_name

INT_TEXT = re.compile(r"[+-]?[0-9]+")
FLOAT_TEXT = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?")


def _need(cond, message):
    if not cond:
        raise BrookRuntimeError(message)


def b_len(x):
    _need(isinstance(x, (str, list, dict)), f"len() of a {type_name(x)}")
    return len(x)


def b_str(x):
    return to_str(x)


def b_int(x):
    if isinstance(x, bool):
        raise BrookRuntimeError("cannot convert bool to int")
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        _need(math.isfinite(x), f"cannot convert {to_str(x)} to int")
        return int(x)
    if isinstance(x, str):
        text = x.strip()
        if not INT_TEXT.fullmatch(text):
            raise BrookRuntimeError(f"invalid integer: {to_str(x, True)}")
        return int(text)
    raise BrookRuntimeError(f"cannot convert {type_name(x)} to int")


def b_float(x):
    if is_number(x):
        return float(x)
    if isinstance(x, str):
        text = x.strip()
        if not FLOAT_TEXT.fullmatch(text):
            raise BrookRuntimeError(f"invalid number: {to_str(x, True)}")
        return float(text)
    raise BrookRuntimeError(f"cannot convert {type_name(x)} to float")


def b_type(x):
    return type_name(x)


def b_range(a, b=None, step=1):
    if b is None:
        a, b = 0, a
    for v in (a, b, step):
        _need(isinstance(v, int) and not isinstance(v, bool), "range() needs integers")
    _need(step != 0, "range() step must not be zero")
    _need(abs((b - a) // step) <= 1_000_000, "range() too long")
    return list(range(a, b, step))


def b_push(lst, x):
    _need(isinstance(lst, list), f"push() needs a list, got {type_name(lst)}")
    lst.append(x)
    return None


def b_pop(lst):
    _need(isinstance(lst, list), f"pop() needs a list, got {type_name(lst)}")
    _need(len(lst) > 0, "pop() from an empty list")
    return lst.pop()


def b_keys(m):
    _need(isinstance(m, dict), f"keys() needs a map, got {type_name(m)}")
    return list(m.keys())


def b_values(m):
    _need(isinstance(m, dict), f"values() needs a map, got {type_name(m)}")
    return list(m.values())


def b_join(lst, sep=""):
    _need(isinstance(lst, list) and isinstance(sep, str), "join() needs a list and a string")
    return sep.join(to_str(x) for x in lst)


def b_split(s, sep=None):
    if sep is None:
        _need(isinstance(s, str), "split() needs a string")
        return s.split()
    _need(isinstance(s, str) and isinstance(sep, str), "split() needs two strings")
    _need(sep != "", "split() separator must not be empty")
    return s.split(sep)


def b_upper(s):
    _need(isinstance(s, str), "upper() needs a string")
    return s.upper()


def b_lower(s):
    _need(isinstance(s, str), "lower() needs a string")
    return s.lower()


def b_abs(x):
    _need(is_number(x), f"abs() of a {type_name(x)}")
    return abs(x)


def _numbers_or_strings(items, what):
    _need(len(items) > 0, f"{what}() of nothing")
    if all(is_number(x) for x in items) or all(isinstance(x, str) for x in items):
        return items
    raise BrookRuntimeError(f"{what}() needs all numbers or all strings")


def _spread(args):
    if len(args) == 1 and isinstance(args[0], list):
        return list(args[0])
    return list(args)


def b_min(*args):
    items = _numbers_or_strings(_spread(args), "min")
    best = items[0]
    for x in items[1:]:
        if x < best:
            best = x
    return best


def b_max(*args):
    items = _numbers_or_strings(_spread(args), "max")
    best = items[0]
    for x in items[1:]:
        if x > best:
            best = x
    return best


def b_sum(lst):
    _need(isinstance(lst, list), "sum() needs a list")
    total = 0
    for x in lst:
        _need(is_number(x), f"sum() of a {type_name(x)}")
        total += x
    return total


def b_sorted(lst):
    _need(isinstance(lst, list), "sorted() needs a list")
    if not lst:
        return []
    return sorted(_numbers_or_strings(list(lst), "sorted"))


def b_reversed(x):
    _need(isinstance(x, (list, str)), "reversed() needs a list or a string")
    return x[::-1]


def b_contains(container, x):
    if isinstance(container, list):
        return any(equals(item, x) for item in container)
    if isinstance(container, dict):
        return any(equals(k, x) for k in container)
    if isinstance(container, str):
        _need(isinstance(x, str), "contains() on a string needs a string")
        return x in container
    raise BrookRuntimeError(f"contains() on a {type_name(container)}")


def b_round(x, digits=0):
    _need(is_number(x), f"round() of a {type_name(x)}")
    _need(isinstance(digits, int) and not isinstance(digits, bool) and digits >= 0, "round() digits must be a non-negative int")
    d = Decimal(repr(x)) if isinstance(x, float) else Decimal(x)
    q = d.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return int(q) if digits == 0 else float(q)


def b_chr(i):
    _need(isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= 0x10FFFF, "chr() needs a code point")
    return chr(i)


def b_ord(s):
    _need(isinstance(s, str) and len(s) == 1, "ord() needs a one-character string")
    return ord(s)


def b_format(fmt, *args):
    _need(isinstance(fmt, str), "format() needs a format string")
    return format_text(fmt, args)


PURE = {
    "len": (b_len, 1, 1),
    "str": (b_str, 1, 1),
    "int": (b_int, 1, 1),
    "float": (b_float, 1, 1),
    "type": (b_type, 1, 1),
    "range": (b_range, 1, 3),
    "push": (b_push, 2, 2),
    "pop": (b_pop, 1, 1),
    "keys": (b_keys, 1, 1),
    "values": (b_values, 1, 1),
    "join": (b_join, 1, 2),
    "split": (b_split, 1, 2),
    "upper": (b_upper, 1, 1),
    "lower": (b_lower, 1, 1),
    "abs": (b_abs, 1, 1),
    "min": (b_min, 1, None),
    "max": (b_max, 1, None),
    "sum": (b_sum, 1, 1),
    "sorted": (b_sorted, 1, 1),
    "reversed": (b_reversed, 1, 1),
    "contains": (b_contains, 2, 2),
    "round": (b_round, 1, 2),
    "chr": (b_chr, 1, 1),
    "ord": (b_ord, 1, 1),
    "format": (b_format, 1, None),
}

BUILTIN_NAMES = tuple(sorted(list(PURE) + ["print"]))


def make_builtins(out):
    """{name: Builtin}; ``print`` appends one line per call to ``out``."""

    def b_print(*args):
        out.append(" ".join(to_str(a) for a in args))
        return None

    table = {name: Builtin(name, fn, lo, hi) for name, (fn, lo, hi) in PURE.items()}
    table["print"] = Builtin("print", b_print, 0, None)
    return table
