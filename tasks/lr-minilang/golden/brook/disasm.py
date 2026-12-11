"""Readable bytecode listings."""

from . import opcodes as op
from .opcodes import Code
from .values import to_str


def describe_constant(value):
    if isinstance(value, Code):
        return f"<code {value.name}>"
    return to_str(value, True)


def disassemble(code, indent=""):
    lines = [f"{indent}== {code.name} =="]
    for i, ins in enumerate(code.instructions):
        if ins.op in (op.CONST, op.MAKE_FUNCTION):
            arg = f"{ins.arg} ({describe_constant(code.constants[ins.arg])})"
        elif ins.op == op.DECLARE:
            name, const = ins.arg
            arg = f"{name}{' const' if const else ''}"
        elif ins.arg is None:
            arg = ""
        else:
            arg = str(ins.arg)
        lines.append(f"{indent}{i:04d} {ins.op:<18} {arg}".rstrip())
    for c in code.constants:
        if isinstance(c, Code):
            lines.extend(disassemble(c, indent + "  "))
    return lines


def constants(code):
    """Every non-code constant, depth first, as printed in listings."""
    out = []
    for c in code.constants:
        if isinstance(c, Code):
            out.extend(constants(c))
        else:
            out.append(describe_constant(c))
    return out


def count_ops(code):
    counts = {}
    for ins in code.instructions:
        counts[ins.op] = counts.get(ins.op, 0) + 1
    for c in code.constants:
        if isinstance(c, Code):
            for k, v in count_ops(c).items():
                counts[k] = counts.get(k, 0) + v
    return dict(sorted(counts.items()))
