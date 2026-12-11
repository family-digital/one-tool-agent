"""Reference implementation of the KESTREL-16 assembler (KAS) and emulator (KEM).

Written from data/SPEC.md. Run from the task folder:
    python -I solution.py            -> prints the answer object as one JSON line
make_data.py imports this module to produce the examples' expected outputs.
"""
import json
import os
import re
import sys
import zlib

MASK = 0xFFFF
LIMIT = 500_000


class AsmError(Exception):
    def __init__(self, line, kind, msg=""):
        super().__init__(f"line {line}: {kind} {msg}")
        self.line, self.kind, self.msg = line, kind, msg


class ExprError(Exception):
    def __init__(self, kind, msg=""):
        super().__init__(f"{kind} {msg}")
        self.kind, self.msg = kind, msg


OPS = {
    "HALT": (0x00, "none"), "NOP": (0x01, "none"), "MOV": (0x02, "rs"), "ST": (0x03, "rm"),
    "ADD": (0x04, "rs"), "ADC": (0x05, "rs"), "SUB": (0x06, "rs"), "SBC": (0x07, "rs"),
    "CMP": (0x08, "rs"), "AND": (0x09, "rs"), "OR": (0x0A, "rs"), "XOR": (0x0B, "rs"),
    "TST": (0x0C, "rs"), "SHL": (0x0D, "rs"), "SHR": (0x0E, "rs"), "SAR": (0x0F, "rs"),
    "ROL": (0x10, "rs"), "ROR": (0x11, "rs"), "MUL": (0x12, "rs"), "MULS": (0x13, "rs"),
    "DIVU": (0x14, "rs"), "MODU": (0x15, "rs"), "DIVS": (0x16, "rs"), "MODS": (0x17, "rs"),
    "NEG": (0x18, "rs"), "NOT": (0x19, "rs"), "LEA": (0x1A, "rm"), "PUSH": (0x1B, "s"),
    "POP": (0x1C, "r"), "JMP": (0x1D, "t"), "CALL": (0x1E, "t"), "RET": (0x1F, "none"),
    "RETI": (0x20, "none"), "JZ": (0x21, "t"), "JNZ": (0x22, "t"), "JC": (0x23, "t"),
    "JNC": (0x24, "t"), "JN": (0x25, "t"), "JNN": (0x26, "t"), "JV": (0x27, "t"),
    "JNV": (0x28, "t"), "JLT": (0x29, "t"), "JGE": (0x2A, "t"), "JLE": (0x2B, "t"),
    "JGT": (0x2C, "t"), "JLEU": (0x2D, "t"), "JGTU": (0x2E, "t"), "DJNZ": (0x2F, "rt"),
    "EI": (0x30, "none"), "DI": (0x31, "none"), "IN": (0x32, "r"), "PUTC": (0x33, "s"),
    "PUTN": (0x34, "s"), "SETT": (0x35, "s"), "GETF": (0x36, "r"), "SETF": (0x37, "s"),
    "SWAP": (0x38, "rs"),
}
ALIASES = {"JEQ": "JZ", "JNE": "JNZ", "JLTU": "JC", "JGEU": "JNC"}
KIND_OF_OPCODE = {code: kind for (code, kind) in OPS.values()}
NAME_OF_OPCODE = {code: name for name, (code, kind) in OPS.items()}
DIRECTIVES = {".org", ".word", ".ascii", ".asciz", ".pstr", ".fill", ".align", ".equ",
              ".entry", ".macro", ".endm", ".if", ".else", ".endif"}

REG_RE = re.compile(r"(?i)^(r[0-7]|sp)$")
GLOBAL_ID = r"[A-Za-z_][A-Za-z0-9_]*"
LABEL_RE = re.compile(r"^\s*(" + GLOBAL_ID + r"|\." + GLOBAL_ID + r"|[1-9])\s*:")


def reg_num(text):
    t = text.strip().upper()
    return 7 if t == "SP" else int(t[1])


def is_reg(text):
    return bool(REG_RE.match(text.strip()))


# ---------------------------------------------------------------- expressions

TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<hex>0[xX][0-9A-Fa-f_]+)
  | (?P<bin>0[bB][01_]+)
  | (?P<numlab>[1-9][bf])(?![A-Za-z0-9_])
  | (?P<dec>[0-9][0-9_]*)
  | (?P<chr>'(?:\\x[0-9A-Fa-f]{2}|\\.|[^\\'])')
  | (?P<id>\.?[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)
  | (?P<op><<|>>|==|!=|<=|>=|[-+*/%&|^~()<>$])
""", re.X)

ESCAPES = {"n": 10, "t": 9, "\\": 92, "'": 39, '"': 34, "0": 0}


def char_value(body):
    """body is the text between quotes of a char literal."""
    if body.startswith("\\x"):
        return int(body[2:], 16)
    if body.startswith("\\"):
        if body[1] not in ESCAPES:
            raise ExprError("SYNTAX", f"unknown escape {body!r}")
        return ESCAPES[body[1]]
    return ord(body)


def tokenize(text):
    toks = []
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ExprError("SYNTAX", f"bad character in expression {text!r}")
        pos = m.end()
        kind = m.lastgroup
        val = m.group()
        if kind == "ws":
            continue
        if kind == "dec":
            if pos < len(text) and (text[pos].isalpha() or text[pos] == "_"):
                raise ExprError("SYNTAX", f"bad number in {text!r}")
            toks.append(("num", int(val.replace("_", ""))))
        elif kind == "hex":
            toks.append(("num", int(val[2:].replace("_", ""), 16)))
        elif kind == "bin":
            toks.append(("num", int(val[2:].replace("_", ""), 2)))
        elif kind == "chr":
            toks.append(("num", char_value(val[1:-1])))
        elif kind == "numlab":
            toks.append(("numlab", val))
        elif kind == "id":
            if is_reg(val):
                raise ExprError("SYNTAX", f"register {val} in expression")
            if val.lower() in ("lo", "hi"):
                toks.append(("fn", val.lower()))
            else:
                toks.append(("sym", val))
        else:
            toks.append(("op", val))
    return toks


class Parser:
    LEVELS = [("==", "!=", "<", ">", "<=", ">="), ("|",), ("^",), ("&",), ("<<", ">>"), ("+", "-"), ("*", "/", "%")]

    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self):
        if not self.toks:
            raise ExprError("SYNTAX", "empty expression")
        node = self.level(0)
        if self.i != len(self.toks):
            raise ExprError("SYNTAX", "trailing tokens in expression")
        return node

    def level(self, k):
        if k == len(self.LEVELS):
            return self.unary()
        node = self.level(k + 1)
        while True:
            t = self.peek()
            if t[0] == "op" and t[1] in self.LEVELS[k]:
                self.take()
                rhs = self.level(k + 1)
                node = ("bin", t[1], node, rhs)
            else:
                return node

    def unary(self):
        t = self.peek()
        if t[0] == "op" and t[1] in ("-", "~", "+"):
            self.take()
            return ("un", t[1], self.unary())
        return self.primary()

    def primary(self):
        t = self.take()
        if t[0] == "num":
            return ("num", t[1])
        if t[0] == "sym":
            return ("sym", t[1])
        if t[0] == "numlab":
            return ("numlab", t[1])
        if t == ("op", "$"):
            return ("here",)
        if t[0] == "fn":
            if self.take() != ("op", "("):
                raise ExprError("SYNTAX", "expected ( after lo/hi")
            inner = self.level(0)
            if self.take() != ("op", ")"):
                raise ExprError("SYNTAX", "expected )")
            return ("fn", t[1], inner)
        if t == ("op", "("):
            inner = self.level(0)
            if self.take() != ("op", ")"):
                raise ExprError("SYNTAX", "expected )")
            return inner
        raise ExprError("SYNTAX", "expected a value")


def parse_expr(text):
    return Parser(tokenize(text)).parse()


def literal_only(node):
    if node[0] == "num":
        return True
    if node[0] == "un":
        return literal_only(node[2])
    if node[0] == "bin":
        return literal_only(node[2]) and literal_only(node[3])
    if node[0] == "fn":
        return literal_only(node[2])
    return False


def tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def evaluate(node, lookup, here):
    k = node[0]
    if k == "num":
        return node[1]
    if k == "here":
        return here
    if k == "sym":
        return lookup(node[1])
    if k == "numlab":
        return lookup(node[1])
    if k == "fn":
        v = evaluate(node[2], lookup, here)
        return v & 0xFF if node[1] == "lo" else (v >> 8) & 0xFF
    if k == "un":
        v = evaluate(node[2], lookup, here)
        return {"-": -v, "+": v, "~": ~v}[node[1]]
    op = node[1]
    a = evaluate(node[2], lookup, here)
    b = evaluate(node[3], lookup, here)
    if op == "+": return a + b
    if op == "-": return a - b
    if op == "*": return a * b
    if op in ("/", "%"):
        if b == 0:
            raise ExprError("DIV_ZERO", "division by zero")
        q = tdiv(a, b)
        return q if op == "/" else a - b * q
    if op in ("<<", ">>"):
        if b < 0 or b > 63:
            raise ExprError("SYNTAX", "shift count out of range")
        return a << b if op == "<<" else a >> b
    if op == "&": return a & b
    if op == "|": return a | b
    if op == "^": return a ^ b
    if op == "==": return int(a == b)
    if op == "!=": return int(a != b)
    if op == "<": return int(a < b)
    if op == ">": return int(a > b)
    if op == "<=": return int(a <= b)
    if op == ">=": return int(a >= b)
    raise AssertionError(op)


# ---------------------------------------------------------------- source scanning

def strip_comment(line):
    out = []
    i = 0
    quote = None
    while i < len(line):
        c = line[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        else:
            if c == ";":
                break
            if c in "\"'":
                quote = c
            out.append(c)
        i += 1
    return "".join(out)


def split_operands(text):
    parts = []
    depth = 0
    cur = []
    quote = None
    i = 0
    while i < len(text):
        c = text[i]
        if quote:
            cur.append(c)
            if c == "\\" and i + 1 < len(text):
                cur.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            cur.append(c)
        elif c in "([":
            depth += 1
            cur.append(c)
        elif c in ")]":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    last = "".join(cur).strip()
    if parts or last:
        parts.append(last)
    return parts


def parse_string(text):
    t = text.strip()
    if len(t) < 2 or t[0] != '"' or t[-1] != '"':
        raise ExprError("SYNTAX", "expected a string literal")
    body = t[1:-1]
    vals = []
    i = 0
    while i < len(body):
        c = body[i]
        if c == "\\":
            if i + 1 >= len(body):
                raise ExprError("SYNTAX", "dangling backslash")
            if body[i + 1] == "x":
                h = body[i + 2:i + 4]
                if not re.fullmatch(r"[0-9A-Fa-f]{2}", h):
                    raise ExprError("SYNTAX", "bad \\x escape")
                vals.append(int(h, 16))
                i += 4
                continue
            if body[i + 1] not in ESCAPES:
                raise ExprError("SYNTAX", "unknown escape")
            vals.append(ESCAPES[body[i + 1]])
            i += 2
            continue
        if c == '"':
            raise ExprError("SYNTAX", "unescaped quote in string")
        vals.append(ord(c))
        i += 1
    return vals


# ---------------------------------------------------------------- operands

def parse_operand(text, target_ok):
    """Return (mode, breg, expr_node, quick_or_None)."""
    t = text.strip()
    if not t:
        raise ExprError("BAD_OPERAND", "empty operand")
    if is_reg(t):
        return (0, reg_num(t), None)
    if t.startswith("#"):
        node = parse_expr(t[1:])
        if literal_only(node):
            v = evaluate(node, None, 0)
            if 0 <= v <= 7:
                return (7, v, None)
        return (1, 0, node)
    m = re.fullmatch(r"-\[\s*([A-Za-z0-9]+)\s*\]", t)
    if m and is_reg(m.group(1)):
        return (6, reg_num(m.group(1)), None)
    m = re.fullmatch(r"\[\s*([A-Za-z0-9]+)\s*\]\s*\+", t)
    if m and is_reg(m.group(1)):
        return (5, reg_num(m.group(1)), None)
    if t.startswith("[") and t.endswith("]"):
        inner = t[1:-1].strip()
        if is_reg(inner):
            return (2, reg_num(inner), None)
        m = re.match(r"(?i)(r[0-7]|sp)(?![A-Za-z0-9_])\s*(.*)$", inner)
        if m:
            rest = m.group(2)
            if not rest or rest[0] not in "+-":
                raise ExprError("BAD_OPERAND", "bad indexed operand")
            return (3, reg_num(m.group(1)), parse_expr(rest))
        return (4, 0, parse_expr(inner))
    if target_ok:
        return (1, 0, parse_expr(t))
    raise ExprError("BAD_OPERAND", f"bad operand {t!r}")


# ---------------------------------------------------------------- assembler

class Assembler:
    def __init__(self, src):
        self.lines = src.split("\n")
        if self.lines and self.lines[-1] == "":
            self.lines.pop()
        self.symbols = {}
        self.numlabs = {}  # digit -> list of (pos, value)
        self.macros = {}
        self.lc = 0
        self.scope = ""
        self.pos = 0
        self.stmts = []  # dicts for pass 2
        self.invocations = 0
        self.entry_stmt = None

    # symbol helpers
    def full_name(self, name, scope):
        return scope + name if name.startswith(".") else name

    def define(self, name, value, line):
        if name.isdigit():
            self.numlabs.setdefault(name, []).append((self.pos, value & MASK))
            return
        full = self.full_name(name, self.scope)
        if full in self.symbols:
            raise AsmError(line, "DUPLICATE_SYMBOL", full)
        self.symbols[full] = value & MASK

    def lookup_factory(self, scope, pos, missing_kind):
        def lookup(name):
            if re.fullmatch(r"[1-9][bf]", name):
                defs = self.numlabs.get(name[0], [])
                if name[1] == "b":
                    cands = [v for (p, v) in defs if p <= pos]
                    if cands:
                        return cands[-1]
                else:
                    cands = [v for (p, v) in defs if p > pos]
                    if cands:
                        return cands[0]
                raise ExprError(missing_kind, name)
            full = self.full_name(name, scope)
            if full not in self.symbols:
                raise ExprError(missing_kind, full)
            return self.symbols[full]
        return lookup

    def eval1(self, text, line):
        """Pass-1 evaluation: only symbols defined so far."""
        try:
            node = parse_expr(text)
            return evaluate(node, self.lookup_factory(self.scope, self.pos, "NOT_YET_DEFINED"), self.lc)
        except ExprError as e:
            raise AsmError(line, e.kind, e.msg)

    def emit_stmt(self, line, kind, payload, size):
        self.stmts.append({"line": line, "addr": self.lc, "scope": self.scope, "pos": self.pos,
                           "kind": kind, "payload": payload, "size": size})
        self.lc += size
        if self.lc > 0x10000:
            raise AsmError(line, "SYNTAX", "address overflow")

    def pass1(self):
        self.process(list(enumerate(self.lines, start=1)), None, 0)

    def process(self, numbered, outer_line, depth):
        """numbered: list of (source_line_no, text). outer_line overrides line numbers (macro expansion)."""
        cond = []  # list of [active, else_seen, parent_active, open_line]
        collecting = None  # (name, params, body, start_line)
        for lineno, raw in numbered:
            line = outer_line if outer_line is not None else lineno
            text = strip_comment(raw)
            words = text.split()
            first = words[0].lower() if words else ""
            if collecting is not None:
                if first == ".endm":
                    name, params, body, _ = collecting
                    self.macros[name] = (params, body)
                    collecting = None
                elif first == ".macro":
                    raise AsmError(line, "MACRO", "nested macro definition")
                else:
                    collecting[2].append(text)
                continue
            active = all(c[0] for c in cond)
            if not active:
                if first == ".if":
                    cond.append([False, False, False, line])
                elif first == ".else":
                    top = cond[-1]
                    if top[1]:
                        raise AsmError(line, "COND", "second .else")
                    top[1] = True
                    if top[2]:
                        top[0] = not top[0]
                elif first == ".endif":
                    cond.pop()
                continue
            # active line: labels
            rest = text
            labels = []
            while True:
                m = LABEL_RE.match(rest)
                if not m:
                    break
                labels.append(m.group(1))
                rest = rest[m.end():]
            rest = rest.strip()
            mword = rest.split(None, 1)
            stmt = mword[0] if mword else ""
            args = mword[1] if len(mword) > 1 else ""
            low = stmt.lower()
            if low in (".macro", ".endm", ".if", ".else", ".endif") and labels:
                raise AsmError(line, "SYNTAX", "label on " + low)
            if low == ".if":
                v = self.eval1(args, line)
                cond.append([v != 0, False, True, line])
                continue
            if low == ".else":
                if not cond:
                    raise AsmError(line, "COND", ".else without .if")
                top = cond[-1]
                if top[1]:
                    raise AsmError(line, "COND", "second .else")
                top[1] = True
                top[0] = not top[0]
                continue
            if low == ".endif":
                if not cond:
                    raise AsmError(line, "COND", ".endif without .if")
                cond.pop()
                continue
            if low == ".endm":
                raise AsmError(line, "MACRO", ".endm without .macro")
            if low == ".macro":
                parts = args.split(None, 1)
                if not parts or not re.fullmatch(GLOBAL_ID, parts[0]):
                    raise AsmError(line, "SYNTAX", "bad macro name")
                name = parts[0]
                if name.upper() in OPS or name.upper() in ALIASES or is_reg(name):
                    raise AsmError(line, "MACRO", "macro name is reserved")
                if name in self.macros:
                    raise AsmError(line, "MACRO", "macro defined twice")
                params = []
                if len(parts) > 1:
                    for p in split_operands(parts[1]):
                        if "=" in p:
                            pn, dv = p.split("=", 1)
                            pn, dv = pn.strip(), dv.strip()
                        else:
                            pn, dv = p.strip(), ""
                        if not re.fullmatch(GLOBAL_ID, pn) or pn in [q[0] for q in params]:
                            raise AsmError(line, "SYNTAX", "bad macro parameter")
                        params.append((pn, dv))
                collecting = (name, params, [], line)
                continue
            # labels
            for lab in labels:
                if is_reg(lab):
                    raise AsmError(line, "SYNTAX", "register name used as label")
                self.define(lab, self.lc, line)
                if not lab.startswith(".") and not lab.isdigit():
                    self.scope = lab
            if not stmt:
                self.pos += 1
                continue
            if low.startswith("."):
                self.directive(low, args, line)
                self.pos += 1
                continue
            up = stmt.upper()
            up = ALIASES.get(up, up)
            if up in OPS:
                self.instruction(up, args, line)
                self.pos += 1
                continue
            if stmt in self.macros:
                self.pos += 1
                self.invoke(stmt, args, line, depth)
                continue
            raise AsmError(line, "UNKNOWN_MNEMONIC", stmt)
        if collecting is not None:
            raise AsmError(collecting[3], "MACRO", "missing .endm")
        if cond:
            raise AsmError(cond[-1][3] if outer_line is None else outer_line, "COND", "missing .endif")

    def invoke(self, name, args, line, depth):
        if depth >= 64:
            raise AsmError(line, "MACRO", "macro nesting too deep")
        params, body = self.macros[name]
        argv = split_operands(args) if args.strip() else []
        if len(argv) > len(params):
            raise AsmError(line, "MACRO", "too many arguments")
        values = {}
        for i, (pn, dv) in enumerate(params):
            values[pn] = argv[i] if i < len(argv) and argv[i] != "" else dv
        number = self.invocations
        self.invocations += 1

        def subst(text):
            def rep(m):
                word = m.group(1)
                if word == "@":
                    return str(number)
                if word in values:
                    return values[word]
                return m.group(0)
            return re.sub(r"\\(@|[A-Za-z_][A-Za-z0-9_]*)", rep, text)

        expanded = [(line, subst(b)) for b in body]
        self.process(expanded, line, depth + 1)

    def directive(self, d, args, line):
        try:
            if d == ".org":
                self.lc = self.eval1(args, line) & MASK
            elif d == ".align":
                n = self.eval1(args, line)
                if n < 1:
                    raise AsmError(line, "SYNTAX", ".align needs a positive value")
                pad = (-self.lc) % n
                if pad:
                    self.emit_stmt(line, "data", [("lit", 0)] * pad, pad)
            elif d == ".fill":
                ops = split_operands(args)
                if len(ops) != 2:
                    raise AsmError(line, "BAD_OPERAND", ".fill takes two operands")
                n = self.eval1(ops[0], line)
                if n < 0 or n > 0x10000:
                    raise AsmError(line, "SYNTAX", ".fill count out of range")
                node = parse_expr(ops[1])
                if n:
                    self.emit_stmt(line, "data", [("expr", node)] * n, n)
            elif d == ".equ":
                ops = split_operands(args)
                if len(ops) != 2:
                    raise AsmError(line, "BAD_OPERAND", ".equ takes two operands")
                name = ops[0]
                if not re.fullmatch(r"\.?" + GLOBAL_ID, name) or is_reg(name):
                    raise AsmError(line, "SYNTAX", "bad .equ name")
                v = self.eval1(ops[1], line)
                self.define(name, v, line)
            elif d == ".word":
                ops = split_operands(args)
                if not ops or any(o == "" for o in ops):
                    raise AsmError(line, "BAD_OPERAND", ".word needs values")
                nodes = [("expr", parse_expr(o)) for o in ops]
                self.emit_stmt(line, "data", nodes, len(nodes))
            elif d in (".ascii", ".asciz", ".pstr"):
                vals = parse_string(args)
                if d == ".asciz":
                    vals = vals + [0]
                elif d == ".pstr":
                    vals = [len(vals)] + vals
                if vals:
                    self.emit_stmt(line, "data", [("lit", v) for v in vals], len(vals))
            elif d == ".entry":
                if self.entry_stmt is not None:
                    raise AsmError(line, "SYNTAX", "second .entry")
                self.entry_stmt = {"line": line, "scope": self.scope, "pos": self.pos,
                                   "node": parse_expr(args), "addr": self.lc}
            else:
                raise AsmError(line, "UNKNOWN_MNEMONIC", d)
        except ExprError as e:
            raise AsmError(line, e.kind, e.msg)

    def instruction(self, name, args, line):
        code, kind = OPS[name]
        ops = split_operands(args) if args.strip() else []
        try:
            want = {"none": 0, "r": 1, "s": 1, "t": 1, "rs": 2, "rm": 2, "rt": 2}[kind]
            if len(ops) != want:
                raise ExprError("BAD_OPERAND", "wrong number of operands")
            a = 0
            if kind in ("r", "rs", "rm", "rt"):
                if not is_reg(ops[0]):
                    raise ExprError("BAD_OPERAND", "expected a register")
                a = reg_num(ops[0])
            if kind == "none" or kind == "r":
                self.emit_stmt(line, "insn", (code, a, 0, 0, None), 1)
                return
            src = ops[-1]
            mode, b, node = parse_operand(src, kind in ("t", "rt"))
            if kind == "rm" and mode in (0, 1, 7):
                raise ExprError("BAD_OPERAND", "memory operand required")
            size = 2 if mode in (1, 3, 4) else 1
            self.emit_stmt(line, "insn", (code, a, b, mode, node), size)
        except ExprError as e:
            raise AsmError(line, e.kind, e.msg)

    def pass2(self):
        mem = [0] * 0x10000
        listing = []
        for s in self.stmts:
            lookup = self.lookup_factory(s["scope"], s["pos"], "UNDEFINED_SYMBOL")
            words = []
            try:
                if s["kind"] == "insn":
                    code, a, b, mode, node = s["payload"]
                    words.append((code << 10) | (a << 7) | (b << 4) | mode)
                    if node is not None:
                        words.append(evaluate(node, lookup, s["addr"]) & MASK)
                else:
                    for k, v in s["payload"]:
                        words.append((v if k == "lit" else evaluate(v, lookup, s["addr"])) & MASK)
            except ExprError as e:
                raise AsmError(s["line"], e.kind, e.msg)
            for i, w in enumerate(words):
                mem[(s["addr"] + i) & MASK] = w
            listing.append((s["addr"], words, s["line"]))
        entry = 0x0100
        if self.entry_stmt is not None:
            e = self.entry_stmt
            try:
                entry = evaluate(e["node"], self.lookup_factory(e["scope"], e["pos"], "UNDEFINED_SYMBOL"),
                                 e["addr"]) & MASK
            except ExprError as ex:
                raise AsmError(e["line"], ex.kind, ex.msg)
        return mem, entry, listing


def assemble(src):
    asm = Assembler(src)
    asm.pass1()
    mem, entry, listing = asm.pass2()
    return mem, entry, listing


def format_listing(src, listing):
    lines = src.split("\n")
    out = []
    for addr, words, line in listing:
        for i in range(0, len(words), 4):
            chunk = " ".join(f"{w:04x}" for w in words[i:i + 4])
            text = lines[line - 1].rstrip() if i == 0 else ""
            out.append(f"{(addr + i) & MASK:04x}: {chunk:<19} | {line:4d} | {text}".rstrip())
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- emulator

READS_A = {"ST", "ADD", "ADC", "SUB", "SBC", "CMP", "AND", "OR", "XOR", "TST", "SHL", "SHR", "SAR",
           "ROL", "ROR", "MUL", "MULS", "DIVU", "MODU", "DIVS", "MODS", "DJNZ"}
USES_SP = {"PUSH", "POP", "CALL", "RET", "RETI"}
COND_JUMPS = {"JZ", "JNZ", "JC", "JNC", "JN", "JNN", "JV", "JNV", "JLT", "JGE", "JLE", "JGT", "JLEU", "JGTU"}


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


class Machine:
    def __init__(self, mem, entry, inq, trace=False):
        self.mem = list(mem)
        self.R = [0] * 8
        self.pc = entry
        self.C = self.Z = self.N = self.V = self.IE = 0
        self.cycles = 0
        self.insns = 0
        self.tags = [None] * 8
        self.period = 0
        self.next_fire = 0
        self.pending = False
        self.last_load = None
        self.out = bytearray()
        self.inq = list(inq)
        self.status = None
        self.trace = [] if trace else None

    def flags(self):
        return self.C | (self.Z << 1) | (self.N << 2) | (self.V << 3) | (self.IE << 4)

    def set_flags(self, v):
        self.C, self.Z, self.N, self.V, self.IE = v & 1, (v >> 1) & 1, (v >> 2) & 1, (v >> 3) & 1, (v >> 4) & 1

    def zn(self, r):
        self.Z = int(r == 0)
        self.N = (r >> 15) & 1

    def read(self, addr):
        idx = (addr >> 2) & 7
        tag = addr >> 5
        if self.tags[idx] == tag:
            return self.mem[addr], 1
        self.tags[idx] = tag
        return self.mem[addr], 5

    def write(self, addr, value):
        self.mem[addr] = value & MASK
        idx = (addr >> 2) & 7
        if self.tags[idx] == addr >> 5:
            return 1
        return 3

    def push(self, value):
        self.R[7] = (self.R[7] - 1) & MASK
        return self.write(self.R[7], value)

    def pop(self):
        v, c = self.read(self.R[7])
        self.R[7] = (self.R[7] + 1) & MASK
        return v, c

    def timer_check(self):
        if self.period > 0:
            while self.next_fire <= self.cycles:
                self.pending = True
                self.next_fire += self.period

    def enter(self, vector, ret_addr):
        cost = 4
        cost += self.push(ret_addr)
        cost += self.push(self.flags())
        self.IE = 0
        self.pc = self.mem[vector]
        self.last_load = None
        return cost

    def run(self):
        mem = self.mem
        R = self.R
        while True:
            if self.insns >= LIMIT:
                self.status = "LIMIT"
                return
            if self.pending and self.IE:
                self.pending = False
                ra = self.pc
                cost = self.enter(1, ra)
                self.cycles += cost
                if self.trace is not None:
                    self.trace.append(f"INT {ra:04x} +{cost} ={self.cycles}")
                self.timer_check()
            pc0 = self.pc
            w = mem[pc0]
            op = w >> 10
            a = (w >> 7) & 7
            b = (w >> 4) & 7
            m = w & 15
            if op not in KIND_OF_OPCODE:
                self.status = "ILLEGAL"
                return
            name = NAME_OF_OPCODE[op]
            kind = KIND_OF_OPCODE[op]
            has_operand = kind in ("rs", "rm", "s", "t", "rt")
            if has_operand and (m > 7 or (kind == "rm" and m in (0, 1, 7))):
                self.status = "ILLEGAL"
                return
            words = 2 if has_operand and m in (1, 3, 4) else 1
            ext = mem[(pc0 + 1) & MASK] if words == 2 else 0
            self.pc = (pc0 + words) & MASK
            cost = words
            # hazard
            reads = set()
            if name in READS_A:
                reads.add(a)
            if has_operand and m in (0, 2, 3, 5, 6):
                reads.add(b)
            if name in USES_SP:
                reads.add(7)
            if self.last_load is not None and self.last_load in reads:
                cost += 1
            new_load = None
            base = 1
            if name in ("MUL", "MULS"):
                base = 4
            elif name in ("DIVU", "MODU", "DIVS", "MODS"):
                base = 10
            cost += base
            av = R[a]
            # operand evaluation
            val = None
            ea = None
            if has_operand:
                if m == 0:
                    val = R[b]
                elif m == 1:
                    val = ext
                elif m == 7:
                    val = b
                else:
                    if m == 2:
                        ea = R[b]
                    elif m == 3:
                        ea = (R[b] + ext) & MASK
                    elif m == 4:
                        ea = ext
                    elif m == 5:
                        ea = R[b]
                        R[b] = (R[b] + 1) & MASK
                    elif m == 6:
                        R[b] = (R[b] - 1) & MASK
                        ea = R[b]
                    if name not in ("ST", "LEA"):
                        val, c = self.read(ea)
                        cost += c
            fault = False
            halted = False
            sett = False
            if name == "HALT":
                halted = True
            elif name == "NOP":
                pass
            elif name == "MOV":
                R[a] = val
                self.zn(val)
                if m in (2, 3, 4, 5, 6):
                    new_load = a
            elif name == "ST":
                cost += self.write(ea, av)
            elif name in ("ADD", "ADC"):
                cin = self.C if name == "ADC" else 0
                r = av + val + cin
                sr = s16(av) + s16(val) + cin
                self.C = int(r > MASK)
                self.V = int(sr < -32768 or sr > 32767)
                r &= MASK
                self.zn(r)
                R[a] = r
            elif name in ("SUB", "SBC", "CMP", "NEG"):
                if name == "NEG":
                    x, y, cin = 0, val, 0
                else:
                    x, y = av, val
                    cin = self.C if name == "SBC" else 0
                r = x - y - cin
                sr = s16(x) - s16(y) - cin
                self.C = int(r < 0)
                self.V = int(sr < -32768 or sr > 32767)
                r &= MASK
                self.zn(r)
                if name != "CMP":
                    R[a] = r
            elif name in ("AND", "OR", "XOR", "TST", "NOT"):
                if name in ("AND", "TST"):
                    r = av & val
                elif name == "OR":
                    r = av | val
                elif name == "XOR":
                    r = av ^ val
                else:
                    r = (~val) & MASK
                self.zn(r)
                self.C = 0
                self.V = 0
                if name != "TST":
                    R[a] = r
            elif name in ("SHL", "SHR", "SAR", "ROL", "ROR"):
                c = val & 15
                if c == 0:
                    r = av
                else:
                    if name == "SHL":
                        r = (av << c) & MASK
                        self.C = (av >> (16 - c)) & 1
                    elif name == "SHR":
                        r = av >> c
                        self.C = (av >> (c - 1)) & 1
                    elif name == "SAR":
                        r = (s16(av) >> c) & MASK
                        self.C = (av >> (c - 1)) & 1
                    elif name == "ROL":
                        r = ((av << c) | (av >> (16 - c))) & MASK
                        self.C = r & 1
                    else:
                        r = ((av >> c) | (av << (16 - c))) & MASK
                        self.C = r >> 15
                self.V = 0
                self.zn(r)
                R[a] = r
            elif name == "MUL":
                p = av * val
                r = p & MASK
                self.C = self.V = int(p > MASK)
                self.zn(r)
                R[a] = r
            elif name == "MULS":
                p = s16(av) * s16(val)
                r = p & MASK
                self.C = self.V = int(p < -32768 or p > 32767)
                self.zn(r)
                R[a] = r
            elif name in ("DIVU", "MODU", "DIVS", "MODS"):
                if val == 0:
                    fault = True
                else:
                    if name == "DIVU":
                        r = av // val
                        self.V = 0
                    elif name == "MODU":
                        r = av % val
                        self.V = 0
                    else:
                        x, y = s16(av), s16(val)
                        q = tdiv(x, y)
                        if name == "DIVS":
                            self.V = int(q == 32768)
                            r = q & MASK
                        else:
                            self.V = 0
                            r = (x - y * q) & MASK
                    self.C = 0
                    self.zn(r)
                    R[a] = r
            elif name == "LEA":
                R[a] = ea
            elif name == "PUSH":
                cost += self.push(val)
            elif name == "POP":
                v, c = self.pop()
                cost += c
                R[a] = v
                new_load = a
            elif name == "JMP":
                self.pc = val
                cost += 1
            elif name == "CALL":
                cost += self.push(self.pc)
                self.pc = val
                cost += 1
            elif name == "RET":
                v, c = self.pop()
                cost += c + 2
                self.pc = v
            elif name == "RETI":
                f, c1 = self.pop()
                v, c2 = self.pop()
                cost += c1 + c2 + 2
                self.set_flags(f)
                self.pc = v
            elif name in COND_JUMPS or name == "DJNZ":
                if name == "DJNZ":
                    R[a] = (av - 1) & MASK
                    taken = R[a] != 0
                else:
                    C, Z, N, V = self.C, self.Z, self.N, self.V
                    taken = {
                        "JZ": Z, "JNZ": not Z, "JC": C, "JNC": not C, "JN": N, "JNN": not N,
                        "JV": V, "JNV": not V, "JLT": N != V, "JGE": N == V,
                        "JLE": Z or (N != V), "JGT": (not Z) and N == V,
                        "JLEU": C or Z, "JGTU": (not C) and (not Z),
                    }[name]
                predicted = val <= pc0
                if taken:
                    cost += 1 if predicted else 3
                    self.pc = val
                else:
                    cost += 3 if predicted else 0
            elif name == "EI":
                self.IE = 1
            elif name == "DI":
                self.IE = 0
            elif name == "IN":
                if self.inq:
                    v = self.inq.pop(0) & MASK
                    self.C = 0
                else:
                    v = MASK
                    self.C = 1
                R[a] = v
                self.zn(v)
            elif name == "PUTC":
                self.out.append(val & 0xFF)
            elif name == "PUTN":
                self.out += str(s16(val)).encode()
            elif name == "SETT":
                self.period = val
                self.pending = False
                sett = True
            elif name == "GETF":
                R[a] = self.flags()
            elif name == "SETF":
                self.set_flags(val & 0x1F)
            elif name == "SWAP":
                r = ((val & 0xFF) << 8) | (val >> 8)
                self.zn(r)
                R[a] = r
            else:
                raise AssertionError(name)
            self.last_load = new_load
            if fault:
                cost += self.enter(2, self.pc)
            self.cycles += cost
            self.insns += 1
            if self.trace is not None:
                self.trace.append(f"{self.insns} {pc0:04x} {w:04x} {name} +{cost} ={self.cycles}")
            if halted:
                self.status = "HALT"
                return
            if sett and self.period > 0:
                self.next_fire = self.cycles + self.period
            self.timer_check()


def parse_input_queue(text):
    return [int(t) & MASK for t in text.split()]


def run_program(src, inq_text="", trace=False):
    """Return (answer_line, details dict)."""
    try:
        mem, entry, listing = assemble(src)
    except AsmError as e:
        ans = f"ERROR {e.line} {e.kind}"
        return ans, {"answer": ans, "error": e, "listing": None}
    image_mem = list(mem)
    mach = Machine(mem, entry, parse_input_queue(inq_text), trace=trace)
    mach.run()
    outcrc = zlib.crc32(bytes(mach.out)) & 0xFFFFFFFF
    memcrc = zlib.crc32(b"".join(w.to_bytes(2, "big") for w in mach.mem)) & 0xFFFFFFFF
    ans = f"{mach.status} {mach.cycles} {mach.insns} {outcrc:08x} {memcrc:08x}"
    return ans, {"answer": ans, "machine": mach, "listing": listing, "entry": entry, "image": image_mem}


def format_report(src, details):
    ans = details["answer"]
    if "error" in details:
        return f"answer: {ans}\n"
    m = details["machine"]
    regs = " ".join(f"R{i}=0x{m.R[i]:04x}" for i in range(8))
    lines = [
        f"answer: {ans}",
        f"status: {m.status}",
        f"pc: 0x{m.pc:04x}",
        f"cycles: {m.cycles}",
        f"instructions: {m.insns}",
        f"registers: {regs}",
        f"flags: C={m.C} Z={m.Z} N={m.N} V={m.V} IE={m.IE}",
        f"entry: 0x{details['entry']:04x}",
        f"output ({len(m.out)} bytes) follows:",
    ]
    return "\n".join(lines) + "\n" + m.out.decode("latin-1")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    indir = os.path.join(here, "data", "inputs")
    answer = {}
    for fn in sorted(os.listdir(indir)):
        if not fn.endswith(".kas"):
            continue
        name = fn[:-4]
        src = open(os.path.join(indir, fn), encoding="utf-8").read()
        inp = os.path.join(indir, name + ".in")
        inq = open(inp, encoding="utf-8").read() if os.path.exists(inp) else ""
        answer[name], _ = run_program(src, inq)
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
