"""Indexing, slicing and iteration (SPEC.md section 5.4)."""

from .errors import BrookRuntimeError
from .values import check_key, to_str, type_name


def _int_index(i, what):
    if not isinstance(i, int) or isinstance(i, bool):
        raise BrookRuntimeError(f"{what} indices must be integers, not {type_name(i)}")
    return i


def index_value(target, i):
    if isinstance(target, (list, str)):
        what = "list" if isinstance(target, list) else "string"
        i = _int_index(i, what)
        n = len(target)
        if i < 0:
            i += n
        if not 0 <= i < n:
            raise BrookRuntimeError(f"{what} index out of range")
        return target[i]
    if isinstance(target, dict):
        key = check_key(i)
        if key not in target:
            raise BrookRuntimeError(f"key not found: {to_str(key, True)}")
        return target[key]
    raise BrookRuntimeError(f"cannot index a {type_name(target)}")


def set_index(target, i, value):
    if isinstance(target, list):
        i = _int_index(i, "list")
        n = len(target)
        j = i + n if i < 0 else i
        if not 0 <= j < n:
            raise BrookRuntimeError("list assignment index out of range")
        target[j] = value
        return
    if isinstance(target, dict):
        target[check_key(i)] = value
        return
    if isinstance(target, str):
        raise BrookRuntimeError("strings cannot be changed in place")
    raise BrookRuntimeError(f"cannot index a {type_name(target)}")


def _bound(b, n, default):
    if b is None:
        return default
    b = _int_index(b, "slice")
    if b < 0:
        b += n
    return min(max(b, 0), n)


def slice_value(target, start, stop):
    if not isinstance(target, (list, str)):
        raise BrookRuntimeError(f"cannot slice a {type_name(target)}")
    n = len(target)
    a = _bound(start, n, 0)
    b = _bound(stop, n, n)
    if a >= b:
        return target[0:0]
    return target[a:b]


def make_iterator(value):
    """The iterator a ``for`` loop runs over (SPEC.md 7.2)."""
    if isinstance(value, list):
        return iter(list(value))
    if isinstance(value, dict):
        return iter(list(value.keys()))
    if isinstance(value, str):
        return iter(value)
    raise BrookRuntimeError(f"cannot iterate over a {type_name(value)}")
