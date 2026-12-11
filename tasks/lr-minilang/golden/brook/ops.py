"""Operators (SPEC.md section 5).  Shared by the folder and the VM."""

from .errors import BrookRuntimeError
from .values import equals, is_number, truthy, type_name


def _fail(message):
    raise BrookRuntimeError(message)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def binary(op, a, b):
    if op == "+":
        if is_number(a) and is_number(b):
            return a + b
        if isinstance(a, str) and isinstance(b, str):
            return a + b
        if isinstance(a, list) and isinstance(b, list):
            return a + b
        _fail(f"cannot add {type_name(a)} and {type_name(b)}")
    if op == "*":
        if is_number(a) and is_number(b):
            return a * b
        if isinstance(a, (str, list)) and _is_int(b):
            return a * max(b, 0)
        if isinstance(b, (str, list)) and _is_int(a):
            return b * max(a, 0)
        _fail(f"cannot multiply {type_name(a)} and {type_name(b)}")
    if not (is_number(a) and is_number(b)):
        _fail(f"unsupported operand types for {op}: {type_name(a)} and {type_name(b)}")
    if op == "-":
        return a - b
    if op == "/":
        if b == 0:
            _fail("division by zero")
        return a / b
    if op == "//":
        if b == 0:
            _fail("division by zero")
        return a // b
    if op == "%":
        if b == 0:
            _fail("modulo by zero")
        return a % b
    if op == "**":
        return power(a, b)
    _fail(f"unknown operator {op}")


def power(a, b):
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        return a**b
    if a == 0 and b < 0:
        _fail("division by zero")
    if a < 0 and not float(b).is_integer():
        _fail("negative number to a fractional power")
    try:
        return float(a) ** b
    except OverflowError:
        _fail("number too large")


def unary(op, v):
    if op == "-":
        if not is_number(v):
            _fail(f"cannot negate a {type_name(v)}")
        return -v
    if op == "not":
        return not truthy(v)
    _fail(f"unknown unary operator {op}")


def compare(op, a, b):
    if op == "==":
        return equals(a, b)
    if op == "!=":
        return not equals(a, b)
    if not ((is_number(a) and is_number(b)) or (isinstance(a, str) and isinstance(b, str))):
        _fail(f"cannot compare {type_name(a)} and {type_name(b)}")
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    _fail(f"unknown comparison {op}")
