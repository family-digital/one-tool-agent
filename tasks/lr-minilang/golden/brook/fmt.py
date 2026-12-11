"""``format()`` placeholders (SPEC.md section 8.2)."""

import re
from decimal import ROUND_HALF_UP, Decimal

from .errors import BrookRuntimeError
from .values import is_number, to_str

SPEC_RE = re.compile(r"^(?::(?P<align>[<>^])?(?P<zero>0)?(?P<width>\d+)?(?:\.(?P<prec>\d+)f)?)?$")


def fixed(value, prec):
    """``value`` as text with exactly ``prec`` decimals (SPEC.md 8.1)."""
    if isinstance(value, float):
        d = Decimal(repr(value))
    else:
        d = Decimal(value)
    q = d.quantize(Decimal(1).scaleb(-prec), rounding=ROUND_HALF_UP)
    return f"{q:f}"


def apply_spec(spec, value):
    m = SPEC_RE.match(spec)
    if not m:
        raise BrookRuntimeError(f"bad format spec '{{{spec}}}'")
    prec = m.group("prec")
    if prec is not None:
        if not is_number(value):
            raise BrookRuntimeError(f"'.{prec}f' needs a number, got {to_str(value, True)}")
        text = fixed(value, int(prec))
    else:
        text = to_str(value)
    width = int(m.group("width") or 0)
    if len(text) >= width:
        return text
    if m.group("zero") and is_number(value):
        sign = "-" if text.startswith("-") else ""
        digits = text[len(sign):]
        return sign + digits.rjust(width - len(sign), "0")
    align = m.group("align") or (">" if is_number(value) else "<")
    if align == ">":
        return text.rjust(width)
    if align == "<":
        return text.ljust(width)
    left = (width - len(text)) // 2
    return " " * left + text + " " * (width - len(text) - left)


def format_text(fmt, args):
    out = []
    i = 0
    used = 0
    while i < len(fmt):
        c = fmt[i]
        if c == "{":
            if fmt.startswith("{{", i):
                out.append("{")
                i += 2
                continue
            j = fmt.find("}", i)
            if j == -1:
                raise BrookRuntimeError("unclosed '{' in format string")
            if used >= len(args):
                raise BrookRuntimeError("not enough arguments for format string")
            out.append(apply_spec(fmt[i + 1:j], args[used]))
            used += 1
            i = j + 1
        elif c == "}":
            if fmt.startswith("}}", i):
                out.append("}")
                i += 2
                continue
            raise BrookRuntimeError("single '}' in format string")
        else:
            out.append(c)
            i += 1
    if used != len(args):
        raise BrookRuntimeError("too many arguments for format string")
    return "".join(out)
