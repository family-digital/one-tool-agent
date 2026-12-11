"""Reference implementation of the TALLY query language (data/SPEC.md).

Run from the task folder:  python -I solution.py   -> one JSON line, one key per query.
make_data.py imports this module to produce the examples' expected outputs.
"""
import datetime
import hashlib
import json
import os
import re
import sys


class TallyError(Exception):
    def __init__(self, kind, msg=""):
        super().__init__(f"{kind}: {msg}")
        self.kind = kind
        self.msg = msg


# ------------------------------------------------------------------ values

class Dec:
    __slots__ = ("n", "s")

    def __init__(self, n, s):
        self.n = n
        self.s = s

    def __repr__(self):
        return f"Dec({fmt_dec(self)})"


def div_round(num, den, mode):
    """Integer quotient num/den rounded: mode 'even' (half to even) or 'away' (half away from zero)."""
    neg = (num < 0) != (den < 0)
    a, b = abs(num), abs(den)
    q, r = divmod(a, b)
    if 2 * r > b or (2 * r == b and (mode == "away" or q % 2 == 1)):
        q += 1
    return -q if neg else q


def rescale(d, s, mode="even"):
    if s >= d.s:
        return Dec(d.n * 10 ** (s - d.s), s)
    return Dec(div_round(d.n, 10 ** (d.s - s), mode), s)


def as_dec(v):
    return v if isinstance(v, Dec) else Dec(v, 0)


def fmt_dec(d):
    n = d.n
    if d.s == 0:
        return str(n)
    sign = "-" if n < 0 else ""
    a = abs(n)
    ip, fp = divmod(a, 10 ** d.s)
    return f"{sign}{ip}.{fp:0{d.s}d}"


def typeof(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, Dec):
        return "dec"
    if isinstance(v, str):
        return "text"
    if isinstance(v, datetime.date):
        return "date"
    raise AssertionError(repr(v))


def is_num(v):
    t = typeof(v)
    return t == "int" or t == "dec"


def num_key(v):
    """Exact value of an int/dec as a (numerator, denominator) comparable via cross-multiplication."""
    if isinstance(v, Dec):
        return (v.n, 10 ** v.s)
    return (v, 1)


def num_cmp(a, b):
    an, ad = num_key(a)
    bn, bd = num_key(b)
    x, y = an * bd, bn * ad
    return (x > y) - (x < y)


def to_text(v):
    t = typeof(v)
    if t == "null":
        return None
    if t == "bool":
        return "true" if v else "false"
    if t == "int":
        return str(v)
    if t == "dec":
        return fmt_dec(v)
    if t == "text":
        return v
    return v.isoformat()


def fmt_value(v):
    return "NULL" if v is None else to_text(v)


def compare(a, b):
    """Comparison for the operators: both non-null. TYPE error for incompatible types."""
    ta, tb = typeof(a), typeof(b)
    if is_num(a) and is_num(b):
        return num_cmp(a, b)
    if ta != tb:
        raise TallyError("TYPE", f"cannot compare {ta} with {tb}")
    if ta == "text":
        return (a > b) - (a < b)
    if ta == "bool":
        return (int(a) > int(b)) - (int(a) < int(b))
    return (a > b) - (a < b)


def sort_key_cmp(a, b):
    """Order used by sort/window order/min/max/median: null first, text by collation."""
    if a is None and b is None:
        return 0
    if a is None:
        return -1
    if b is None:
        return 1
    ta, tb = typeof(a), typeof(b)
    if ta == "text" and tb == "text":
        la, lb = a.lower(), b.lower()
        if la != lb:
            return -1 if la < lb else 1
        return (a > b) - (a < b)
    return compare(a, b)


def same_value(a, b):
    """Equality for grouping and distinct: nulls equal each other; numbers by value."""
    if a is None or b is None:
        return a is None and b is None
    if is_num(a) and is_num(b):
        return num_cmp(a, b) == 0
    if typeof(a) != typeof(b):
        return False
    return a == b


def group_key(v):
    """Hashable key consistent with same_value."""
    if v is None:
        return ("null",)
    t = typeof(v)
    if t in ("int", "dec"):
        n, d = num_key(v)
        # normalise the fraction n/d (d is a power of ten)
        while d > 1 and n % 10 == 0:
            n //= 10
            d //= 10
        return ("num", n, d)
    return (t, v)


# ------------------------------------------------------------------ CSV loading

DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def parse_date(text):
    m = DATE_RE.match(text)
    if not m:
        raise TallyError("DATA", f"bad date {text!r}")
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))


def parse_csv_line(line):
    fields = []
    i = 0
    n = len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            buf = []
            while True:
                if i >= n:
                    raise TallyError("DATA", "unterminated quote")
                c = line[i]
                if c == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(c)
                i += 1
            fields.append(("q", "".join(buf)))
        else:
            j = line.find(",", i)
            if j < 0:
                j = n
            fields.append(("u", line[i:j]))
            i = j
        if i >= n:
            break
        if line[i] != ",":
            raise TallyError("DATA", "expected comma")
        i += 1
        if i == n:
            fields.append(("u", ""))
            break
    return fields


def convert(field, typ):
    kind, text = field
    if kind == "u" and text == "":
        return None
    if typ == "text":
        return text
    if kind == "q" and text == "":
        return None
    if typ == "int":
        return int(text)
    if typ == "dec":
        m = re.fullmatch(r"(-?)(\d+)(?:\.(\d+))?", text)
        if not m:
            raise TallyError("DATA", f"bad dec {text!r}")
        frac = m.group(3) or ""
        n = int(m.group(2) + frac)
        return Dec(-n if m.group(1) else n, len(frac))
    if typ == "date":
        return parse_date(text)
    if typ == "bool":
        if text not in ("true", "false"):
            raise TallyError("DATA", f"bad bool {text!r}")
        return text == "true"
    raise TallyError("DATA", f"bad type {typ}")


def load_table(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    header = [h.split(":") for h in lines[0].split(",")]
    cols = [h[0] for h in header]
    types = [h[1] for h in header]
    rows = []
    for line in lines[1:]:
        fields = parse_csv_line(line)
        if len(fields) != len(cols):
            raise TallyError("DATA", f"wrong field count in {path}: {line!r}")
        rows.append(tuple(convert(f, t) for f, t in zip(fields, types)))
    return Relation(cols, rows)


class Relation:
    def __init__(self, cols, rows):
        self.cols = list(cols)
        self.rows = rows

    def index(self, name):
        try:
            return self.cols.index(name)
        except ValueError:
            raise TallyError("NAME", f"unknown column {name}")


# ------------------------------------------------------------------ lexer

KEYWORDS = {"from", "where", "derive", "select", "drop", "rename", "join", "on", "kind", "group", "agg",
            "sort", "take", "offset", "distinct", "window", "partition", "order", "compute", "append",
            "let", "as", "and", "or", "not", "is", "null", "true", "false", "in", "between"}

TOKEN_RE = re.compile(r"""
    (?P<ws>\s+|\#[^\n]*)
  | (?P<date>@\d{4}-\d{2}-\d{2})
  | (?P<dec>\d+\.\d+)
  | (?P<int>\d+)
  | (?P<str>"(?:\\.|[^"\\\n])*")
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|<=|>=|\+\+|//|[-+*/%<>(),=|.;])
""", re.X)


def lex(text):
    toks = []
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise TallyError("SYNTAX", f"unexpected character {text[pos]!r}")
        pos = m.end()
        k = m.lastgroup
        v = m.group()
        if k == "ws":
            continue
        if k == "date":
            try:
                toks.append(("lit", parse_date(v[1:])))
            except ValueError:
                raise TallyError("SYNTAX", f"bad date literal {v}")
        elif k == "dec":
            ip, fp = v.split(".")
            toks.append(("lit", Dec(int(ip + fp), len(fp))))
        elif k == "int":
            toks.append(("lit", int(v)))
        elif k == "str":
            body = v[1:-1]
            out = []
            i = 0
            while i < len(body):
                c = body[i]
                if c == "\\":
                    e = body[i + 1]
                    if e not in 'nt"\\':
                        raise TallyError("SYNTAX", f"bad escape \\{e}")
                    out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}[e])
                    i += 2
                else:
                    out.append(c)
                    i += 1
            toks.append(("lit", "".join(out)))
        elif k == "name":
            if v in KEYWORDS:
                if v == "true":
                    toks.append(("lit", True))
                elif v == "false":
                    toks.append(("lit", False))
                elif v == "null":
                    toks.append(("nulllit", None))
                else:
                    toks.append(("kw", v))
            else:
                toks.append(("name", v))
        else:
            toks.append(("op", v))
    toks.append(("eof", None))
    return toks


# ------------------------------------------------------------------ parser

SCALAR_FUNCS = {
    "upper": (1, 1), "lower": (1, 1), "len": (1, 1), "substr": (3, 3), "trim": (1, 1),
    "replace": (3, 3), "coalesce": (1, None), "if": (3, 3), "round": (2, 2), "abs": (1, 1),
    "year": (1, 1), "month": (1, 1), "day": (1, 1), "weekday": (1, 1), "month_start": (1, 1),
    "add_months": (2, 2), "to_text": (1, 1), "to_int": (1, 1), "to_dec": (2, 2),
    "greatest": (1, None), "least": (1, None), "contains": (2, 2), "starts_with": (2, 2),
}
AGG_FUNCS = {
    "count": (0, 1), "count_distinct": (1, 1), "sum": (1, 1), "avg": (1, 1), "min": (1, 1),
    "max": (1, 1), "first": (1, 1), "last": (1, 1), "median": (1, 1), "string_agg": (2, 2),
    "count_if": (1, 1),
}
WINDOW_FUNCS = {
    "row_number": (0, 0), "rank": (0, 0), "dense_rank": (0, 0), "running_sum": (1, 1),
    "lag": (2, 2), "lead": (2, 2), "part_sum": (1, 1), "part_count": (0, 0),
}


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def peek(self, k=0):
        return self.toks[self.i + k]

    def take(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def is_(self, kind, val=None):
        t = self.peek()
        return t[0] == kind and (val is None or t[1] == val)

    def expect(self, kind, val=None):
        t = self.take()
        if t[0] != kind or (val is not None and t[1] != val):
            raise TallyError("SYNTAX", f"expected {val or kind}, got {t[1]!r}")
        return t

    def name(self):
        return self.expect("name")[1]

    # program
    def program(self):
        lets = []
        while self.is_("kw", "let"):
            self.take()
            n = self.name()
            self.expect("op", "=")
            p = self.pipeline()
            self.expect("op", ";")
            lets.append((n, p))
        main = self.pipeline()
        if self.is_("op", ";"):
            self.take()
        self.expect("eof")
        return lets, main

    def pipeline(self):
        self.expect("kw", "from")
        src = self.name()
        stages = [("from", src)]
        while self.is_("op", "|"):
            self.take()
            stages.append(self.stage())
        return stages

    def stage(self):
        t = self.take()
        if t[0] != "kw":
            raise TallyError("SYNTAX", f"expected a stage, got {t[1]!r}")
        k = t[1]
        if k == "where":
            return ("where", self.expr())
        if k == "derive":
            return ("derive", self.assignments())
        if k == "select":
            items = []
            while True:
                n = self.name()
                if self.is_("op", "="):
                    self.take()
                    items.append((n, self.expr()))
                else:
                    items.append((n, None))
                if not self.is_("op", ","):
                    break
                self.take()
            return ("select", items)
        if k == "drop":
            return ("drop", self.names())
        if k == "rename":
            pairs = []
            while True:
                a = self.name()
                self.expect("kw", "as")
                b = self.name()
                pairs.append((a, b))
                if not self.is_("op", ","):
                    break
                self.take()
            return ("rename", pairs)
        if k == "join":
            src = self.name()
            alias = src
            if self.is_("kw", "as"):
                self.take()
                alias = self.name()
            self.expect("kw", "on")
            cond = self.expr()
            kind = "inner"
            if self.is_("kw", "kind"):
                self.take()
                kind = self.name()
                if kind not in ("inner", "left", "anti", "semi"):
                    raise TallyError("SYNTAX", f"bad join kind {kind}")
            return ("join", src, alias, cond, kind)
        if k == "group":
            keys = []
            if not self.is_("kw", "agg") and not self.at_stage_end():
                while True:
                    n = self.name()
                    if self.is_("op", "="):
                        self.take()
                        keys.append((n, self.expr()))
                    else:
                        keys.append((n, None))
                    if not self.is_("op", ","):
                        break
                    self.take()
            aggs = []
            if self.is_("kw", "agg"):
                self.take()
                aggs = self.assignments()
            return ("group", keys, aggs)
        if k == "sort":
            return ("sort", self.sort_keys())
        if k == "take":
            n = self.expect("lit")[1]
            off = 0
            if self.is_("kw", "offset"):
                self.take()
                off = self.expect("lit")[1]
            if typeof(n) != "int" or typeof(off) != "int":
                raise TallyError("SYNTAX", "take needs integers")
            return ("take", n, off)
        if k == "distinct":
            cols = []
            if self.is_("name"):
                cols = self.names()
            return ("distinct", cols)
        if k == "window":
            part, order = [], []
            if self.is_("kw", "partition"):
                self.take()
                part = self.names()
            if self.is_("kw", "order"):
                self.take()
                order = self.sort_keys()
            self.expect("kw", "compute")
            return ("window", part, order, self.assignments())
        if k == "append":
            return ("append", self.name())
        raise TallyError("SYNTAX", f"unknown stage {k}")

    def at_stage_end(self):
        return self.is_("op", "|") or self.is_("op", ";") or self.is_("eof")

    def names(self):
        out = [self.name()]
        while self.is_("op", ","):
            self.take()
            out.append(self.name())
        return out

    def sort_keys(self):
        out = []
        while True:
            desc = False
            if self.is_("op", "-"):
                self.take()
                desc = True
            out.append((self.name(), desc))
            if not self.is_("op", ","):
                break
            self.take()
        return out

    def assignments(self):
        out = []
        while True:
            n = self.name()
            self.expect("op", "=")
            out.append((n, self.expr()))
            if not self.is_("op", ","):
                break
            self.take()
        return out

    # expressions
    def expr(self):
        return self.or_()

    def or_(self):
        e = self.and_()
        while self.is_("kw", "or"):
            self.take()
            e = ("or", e, self.and_())
        return e

    def and_(self):
        e = self.not_()
        while self.is_("kw", "and"):
            self.take()
            e = ("and", e, self.not_())
        return e

    def not_(self):
        if self.is_("kw", "not"):
            self.take()
            return ("not", self.not_())
        return self.cmp()

    def cmp(self):
        e = self.concat()
        t = self.peek()
        if t[0] == "op" and t[1] in ("==", "!=", "<", "<=", ">", ">="):
            self.take()
            e = ("cmp", t[1], e, self.concat())
        elif t == ("kw", "is"):
            self.take()
            neg = False
            if self.is_("kw", "not"):
                self.take()
                neg = True
            self.expect("nulllit")
            e = ("isnull", e, neg)
        elif t == ("kw", "in") or (t == ("kw", "not") and self.peek(1)[1] in ("in", "between")):
            neg = False
            if t == ("kw", "not"):
                self.take()
                neg = True
            if self.is_("kw", "in"):
                self.take()
                self.expect("op", "(")
                items = [self.expr()]
                while self.is_("op", ","):
                    self.take()
                    items.append(self.expr())
                self.expect("op", ")")
                e = ("in", e, items)
            else:
                self.expect("kw", "between")
                lo = self.concat()
                self.expect("kw", "and")
                hi = self.concat()
                e = ("between", e, lo, hi)
            if neg:
                e = ("not", e)
        elif t == ("kw", "between"):
            self.take()
            lo = self.concat()
            self.expect("kw", "and")
            hi = self.concat()
            e = ("between", e, lo, hi)
        t = self.peek()
        if (t[0] == "op" and t[1] in ("==", "!=", "<", "<=", ">", ">=")) or t in (("kw", "is"), ("kw", "in"), ("kw", "between")):
            raise TallyError("SYNTAX", "comparisons do not chain")
        return e

    def concat(self):
        e = self.add()
        while self.is_("op", "++"):
            self.take()
            e = ("arith", "++", e, self.add())
        return e

    def add(self):
        e = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            e = ("arith", op, e, self.mul())
        return e

    def mul(self):
        e = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "//", "%"):
            op = self.take()[1]
            e = ("arith", op, e, self.unary())
        return e

    def unary(self):
        if self.is_("op", "-"):
            self.take()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        t = self.take()
        if t[0] == "lit":
            return ("lit", t[1])
        if t[0] == "nulllit":
            return ("lit", None)
        if t == ("op", "("):
            e = self.expr()
            self.expect("op", ")")
            return e
        if t[0] == "name":
            if self.is_("op", "("):
                self.take()
                args = []
                if not self.is_("op", ")"):
                    args.append(self.expr())
                    while self.is_("op", ","):
                        self.take()
                        args.append(self.expr())
                self.expect("op", ")")
                fname = t[1]
                for table in (SCALAR_FUNCS, AGG_FUNCS, WINDOW_FUNCS):
                    if fname in table:
                        check_arity(fname, args, table)
                if fname == "string_agg" and (args[1][0] != "lit" or typeof(args[1][1]) != "text"):
                    raise TallyError("SYNTAX", "string_agg separator must be a text literal")
                if fname in ("lag", "lead") and (args[1][0] != "lit" or typeof(args[1][1]) != "int"):
                    raise TallyError("SYNTAX", "lag/lead offset must be an integer literal")
                return ("call", fname, args)
            if self.is_("op", "."):
                self.take()
                return ("qcol", t[1], self.name())
            return ("col", t[1])
        raise TallyError("SYNTAX", f"unexpected {t[1]!r}")


# ------------------------------------------------------------------ compilation (name resolution)

def check_arity(name, args, table):
    lo, hi = table[name]
    if len(args) < lo or (hi is not None and len(args) > hi):
        raise TallyError("SYNTAX", f"wrong number of arguments to {name}")


def compile_expr(e, ctx):
    """ctx: dict with 'cols' (list), optional 'right' (alias, cols), 'agg' (key cols allowed + agg mode).
    Returns a closure-free tree with column indexes resolved."""
    k = e[0]
    if k == "lit":
        return e
    if k == "col":
        if ctx.get("agg"):
            if e[1] not in ctx["keys"]:
                raise TallyError("NAME", f"{e[1]} is not a grouping key")
            return ("key", ctx["keys"].index(e[1]))
        if e[1] not in ctx["cols"]:
            raise TallyError("NAME", f"unknown column {e[1]}")
        return ("col", ctx["cols"].index(e[1]))
    if k == "qcol":
        right = ctx.get("right")
        if right is None or e[1] != right[0]:
            raise TallyError("NAME", f"unknown qualifier {e[1]}")
        if e[2] not in right[1]:
            raise TallyError("NAME", f"unknown column {e[1]}.{e[2]}")
        return ("rcol", right[1].index(e[2]))
    if k == "call":
        name, args = e[1], e[2]
        if ctx.get("agg") and name in AGG_FUNCS and not ctx.get("in_agg"):
            inner = dict(ctx)
            inner["agg"] = False
            inner["in_agg"] = True
            return ("agg", name, [compile_expr(a, inner) for a in args])
        if name in SCALAR_FUNCS:
            return ("call", name, [compile_expr(a, ctx) for a in args])
        raise TallyError("NAME", f"unknown function {name}")
    if k in ("and", "or"):
        return (k, compile_expr(e[1], ctx), compile_expr(e[2], ctx))
    if k == "not":
        return ("not", compile_expr(e[1], ctx))
    if k == "neg":
        return ("neg", compile_expr(e[1], ctx))
    if k == "cmp":
        return ("cmp", e[1], compile_expr(e[2], ctx), compile_expr(e[3], ctx))
    if k == "arith":
        return ("arith", e[1], compile_expr(e[2], ctx), compile_expr(e[3], ctx))
    if k == "isnull":
        return ("isnull", compile_expr(e[1], ctx), e[2])
    if k == "in":
        return ("in", compile_expr(e[1], ctx), [compile_expr(x, ctx) for x in e[2]])
    if k == "between":
        return ("between", compile_expr(e[1], ctx), compile_expr(e[2], ctx), compile_expr(e[3], ctx))
    raise AssertionError(k)


# ------------------------------------------------------------------ evaluation

def need_bool(v):
    if v is not None and typeof(v) != "bool":
        raise TallyError("TYPE", f"expected bool, got {typeof(v)}")
    return v


def arith(op, a, b):
    if op == "++":
        if a is None or b is None:
            return None
        return to_text(a) + to_text(b)
    if a is None or b is None:
        # still a type error for obviously bad operand types? No: null short-circuits arithmetic.
        return None
    ta, tb = typeof(a), typeof(b)
    if op in ("+", "-"):
        if ta == "date" and tb == "int":
            return a + datetime.timedelta(days=b if op == "+" else -b)
        if op == "+" and ta == "int" and tb == "date":
            return b + datetime.timedelta(days=a)
        if op == "-" and ta == "date" and tb == "date":
            return (a - b).days
        if not (is_num(a) and is_num(b)):
            raise TallyError("TYPE", f"{ta} {op} {tb}")
        if ta == "int" and tb == "int":
            return a + b if op == "+" else a - b
        da, db = as_dec(a), as_dec(b)
        s = max(da.s, db.s)
        x, y = rescale(da, s).n, rescale(db, s).n
        return Dec(x + y if op == "+" else x - y, s)
    if not (is_num(a) and is_num(b)):
        raise TallyError("TYPE", f"{ta} {op} {tb}")
    if op == "*":
        if ta == "int" and tb == "int":
            return a * b
        da, db = as_dec(a), as_dec(b)
        r = Dec(da.n * db.n, da.s + db.s)
        return rescale(r, 6) if r.s > 6 else r
    if op == "/":
        da, db = as_dec(a), as_dec(b)
        if db.n == 0:
            return None
        num = da.n * 10 ** (db.s + 6)
        den = db.n * 10 ** da.s
        return Dec(div_round(num, den, "even"), 6)
    if op in ("//", "%"):
        if ta != "int" or tb != "int":
            raise TallyError("TYPE", f"{ta} {op} {tb}")
        if b == 0:
            return None
        return a // b if op == "//" else a % b
    raise AssertionError(op)


def days_in_month(y, m):
    if m == 12:
        return 31
    return (datetime.date(y, m + 1, 1) - datetime.date(y, m, 1)).days


def call_scalar(name, args, row, env):
    if name == "coalesce":
        for a in args:
            v = ev(a, row, env)
            if v is not None:
                return v
        return None
    if name == "if":
        c = need_bool(ev(args[0], row, env))
        return ev(args[1], row, env) if c is True else ev(args[2], row, env)
    vals = [ev(a, row, env) for a in args]
    if name in ("greatest", "least"):
        best = None
        for v in vals:
            if v is None:
                continue
            if best is None:
                best = v
            else:
                c = sort_key_cmp(v, best)
                if (name == "greatest" and c > 0) or (name == "least" and c < 0):
                    best = v
        return best
    if any(v is None for v in vals):
        return None
    t = [typeof(v) for v in vals]

    def want(i, *types):
        if t[i] not in types:
            raise TallyError("TYPE", f"{name} argument {i + 1} must be {'/'.join(types)}, got {t[i]}")

    if name in ("upper", "lower", "len", "trim"):
        want(0, "text")
        s = vals[0]
        if name == "upper":
            return s.upper()
        if name == "lower":
            return s.lower()
        if name == "len":
            return len(s)
        return s.strip(" ")
    if name == "substr":
        want(0, "text")
        want(1, "int")
        want(2, "int")
        s, start, n = vals
        first = max(start, 1)
        last = start + n - 1
        if last < first:
            return ""
        return s[first - 1:last]
    if name == "replace":
        for i in range(3):
            want(i, "text")
        if vals[1] == "":
            return vals[0]
        return vals[0].replace(vals[1], vals[2])
    if name == "contains":
        want(0, "text")
        want(1, "text")
        return vals[1] in vals[0]
    if name == "starts_with":
        want(0, "text")
        want(1, "text")
        return vals[0].startswith(vals[1])
    if name == "round":
        want(0, "int", "dec")
        want(1, "int")
        x, n = vals
        if n < 0 or n > 6:
            raise TallyError("TYPE", "round places must be 0..6")
        if t[0] == "int":
            return x
        return rescale(x, n, "away")
    if name == "abs":
        want(0, "int", "dec")
        x = vals[0]
        return abs(x) if t[0] == "int" else Dec(abs(x.n), x.s)
    if name in ("year", "month", "day", "weekday", "month_start"):
        want(0, "date")
        d = vals[0]
        if name == "year":
            return d.year
        if name == "month":
            return d.month
        if name == "day":
            return d.day
        if name == "weekday":
            return d.isoweekday()
        return d.replace(day=1)
    if name == "add_months":
        want(0, "date")
        want(1, "int")
        d, n = vals
        mi = d.year * 12 + (d.month - 1) + n
        y, m = divmod(mi, 12)
        m += 1
        return datetime.date(y, m, min(d.day, days_in_month(y, m)))
    if name == "to_text":
        return to_text(vals[0])
    if name == "to_int":
        want(0, "int", "dec", "text")
        x = vals[0]
        if t[0] == "int":
            return x
        if t[0] == "dec":
            q = abs(x.n) // 10 ** x.s
            return -q if x.n < 0 else q
        m = re.fullmatch(r" *([+-]?[0-9]+) *", x)
        return int(m.group(1)) if m else None
    if name == "to_dec":
        want(0, "int", "dec", "text")
        want(1, "int")
        x, s = vals
        if s < 0 or s > 6:
            raise TallyError("TYPE", "to_dec scale must be 0..6")
        if t[0] == "text":
            m = re.fullmatch(r" *([+-]?)([0-9]+)(?:\.([0-9]+))? *", x)
            if not m:
                return None
            frac = m.group(3) or ""
            n = int(m.group(2) + frac)
            x = Dec(-n if m.group(1) == "-" else n, len(frac))
        return rescale(as_dec(x), s, "even")
    raise AssertionError(name)


def ev(e, row, env):
    k = e[0]
    if k == "lit":
        return e[1]
    if k == "col":
        return row[e[1]]
    if k == "rcol":
        return env["right_row"][e[1]]
    if k == "key":
        return env["key_values"][e[1]]
    if k == "agg":
        return aggregate(e[1], e[2], env["group_rows"], env)
    if k == "and":
        a = need_bool(ev(e[1], row, env))
        if a is False:
            return False
        b = need_bool(ev(e[2], row, env))
        if b is False:
            return False
        if a is None or b is None:
            return None
        return True
    if k == "or":
        a = need_bool(ev(e[1], row, env))
        if a is True:
            return True
        b = need_bool(ev(e[2], row, env))
        if b is True:
            return True
        if a is None or b is None:
            return None
        return False
    if k == "not":
        a = need_bool(ev(e[1], row, env))
        return None if a is None else not a
    if k == "neg":
        a = ev(e[1], row, env)
        if a is None:
            return None
        if typeof(a) == "int":
            return -a
        if typeof(a) == "dec":
            return Dec(-a.n, a.s)
        raise TallyError("TYPE", f"cannot negate {typeof(a)}")
    if k == "cmp":
        a = ev(e[2], row, env)
        b = ev(e[3], row, env)
        if a is None or b is None:
            return None
        c = compare(a, b)
        return {"==": c == 0, "!=": c != 0, "<": c < 0, "<=": c <= 0, ">": c > 0, ">=": c >= 0}[e[1]]
    if k == "arith":
        a = ev(e[2], row, env)
        b = ev(e[3], row, env)
        return arith(e[1], a, b)
    if k == "isnull":
        v = ev(e[1], row, env)
        return (v is not None) if e[2] else (v is None)
    if k == "in":
        x = ev(e[1], row, env)
        vals = [ev(i, row, env) for i in e[2]]
        if x is None:
            return None
        saw_null = False
        found = False
        for v in vals:
            if v is None:
                saw_null = True
            elif compare(x, v) == 0:
                found = True
        if found:
            return True
        return None if saw_null else False
    if k == "between":
        x = ev(e[1], row, env)
        lo = ev(e[2], row, env)
        hi = ev(e[3], row, env)
        a = None if (x is None or lo is None) else compare(x, lo) >= 0
        b = None if (x is None or hi is None) else compare(x, hi) <= 0
        if a is False or b is False:
            return False
        if a is None or b is None:
            return None
        return True
    if k == "call":
        return call_scalar(e[1], e[2], row, env)
    raise AssertionError(k)


def sorted_values(vals):
    import functools
    return sorted(vals, key=functools.cmp_to_key(sort_key_cmp))


def aggregate(name, args, rows, env):
    def values(i=0):
        return [ev(args[i], r, env) for r in rows]

    if name == "count":
        if not args:
            return len(rows)
        return sum(1 for v in values() if v is not None)
    if name == "count_if":
        n = 0
        for r in rows:
            if need_bool(ev(args[0], r, env)) is True:
                n += 1
        return n
    if name == "count_distinct":
        return len({group_key(v) for v in values() if v is not None})
    if name == "sum":
        vals = [v for v in values() if v is not None]
        if not vals:
            return None
        for v in vals:
            if not is_num(v):
                raise TallyError("TYPE", f"sum of {typeof(v)}")
        if all(typeof(v) == "int" for v in vals):
            return sum(vals)
        s = max(as_dec(v).s for v in vals)
        return Dec(sum(rescale(as_dec(v), s).n for v in vals), s)
    if name == "avg":
        vals = [v for v in values() if v is not None]
        if not vals:
            return None
        for v in vals:
            if not is_num(v):
                raise TallyError("TYPE", f"avg of {typeof(v)}")
        s = max(as_dec(v).s for v in vals)
        total = sum(rescale(as_dec(v), s).n for v in vals)
        return Dec(div_round(total * 10 ** 6, len(vals) * 10 ** s, "even"), 6)
    if name in ("min", "max"):
        best = None
        for v in values():
            if v is None:
                continue
            if best is None:
                best = v
                continue
            c = sort_key_cmp(v, best)
            if (name == "min" and c < 0) or (name == "max" and c > 0):
                best = v
        return best
    if name in ("first", "last"):
        if not rows:
            return None
        return ev(args[0], rows[0] if name == "first" else rows[-1], env)
    if name == "median":
        vals = [v for v in values() if v is not None]
        if not vals:
            return None
        vals = sorted_values(vals)
        return vals[(len(vals) - 1) // 2]
    if name == "string_agg":
        sep = args[1][1]
        vals = [to_text(v) for v in values() if v is not None]
        if not vals:
            return None
        return sep.join(vals)
    raise AssertionError(name)


# ------------------------------------------------------------------ stages

class Engine:
    def __init__(self, tables, lets):
        self.tables = tables
        self.let_order = [n for n, _ in lets]
        self.let_defs = dict(lets)
        self.let_cache = {}
        self.visible = len(lets)  # how many lets the pipeline being evaluated may see

    def source(self, name):
        if name in self.let_order[:self.visible]:
            if name not in self.let_cache:
                saved = self.visible
                self.visible = self.let_order.index(name)
                try:
                    self.let_cache[name] = self.run(self.let_defs[name])
                finally:
                    self.visible = saved
            return self.let_cache[name]
        if name in self.tables:
            return self.tables[name]
        raise TallyError("NAME", f"unknown table {name}")

    def run(self, stages):
        rel = self.source(stages[0][1])
        for st in stages[1:]:
            rel = getattr(self, "st_" + st[0])(rel, *st[1:])
        return rel

    def st_where(self, rel, cond):
        c = compile_expr(cond, {"cols": rel.cols})
        env = {}
        out = [r for r in rel.rows if need_bool(ev(c, r, env)) is True]
        return Relation(rel.cols, out)

    def st_derive(self, rel, assigns):
        cols = list(rel.cols)
        compiled = []
        for name, e in assigns:
            c = compile_expr(e, {"cols": cols})
            if name in cols:
                idx = cols.index(name)
            else:
                cols.append(name)
                idx = len(cols) - 1
            compiled.append((idx, c))
        env = {}
        out = []
        width = len(cols)
        for r in rel.rows:
            row = list(r) + [None] * (width - len(r))
            for idx, c in compiled:
                row[idx] = ev(c, row, env)
            out.append(tuple(row))
        return Relation(cols, out)

    def st_select(self, rel, items):
        names = [n for n, _ in items]
        if len(set(names)) != len(names):
            raise TallyError("NAME", "duplicate output column")
        compiled = []
        for n, e in items:
            compiled.append(compile_expr(e if e is not None else ("col", n), {"cols": rel.cols}))
        env = {}
        out = [tuple(ev(c, r, env) for c in compiled) for r in rel.rows]
        return Relation(names, out)

    def st_drop(self, rel, names):
        idx = []
        for n in names:
            idx.append(rel.index(n))
        keep = [i for i in range(len(rel.cols)) if i not in idx]
        return Relation([rel.cols[i] for i in keep], [tuple(r[i] for i in keep) for r in rel.rows])

    def st_rename(self, rel, pairs):
        cols = list(rel.cols)
        for a, b in pairs:
            if a not in cols:
                raise TallyError("NAME", f"unknown column {a}")
            i = cols.index(a)
            if b in cols and b != a:
                raise TallyError("NAME", f"column {b} exists")
            cols[i] = b
        return Relation(cols, rel.rows)

    def st_join(self, rel, src, alias, cond, kind):
        right = self.source(src)
        c = compile_expr(cond, {"cols": rel.cols, "right": (alias, right.cols)})
        if kind in ("inner", "left"):
            new_cols = list(rel.cols)
            for rc in right.cols:
                if rc in new_cols:
                    nn = alias + "_" + rc
                    if nn in new_cols:
                        raise TallyError("NAME", f"column {nn} exists")
                    new_cols.append(nn)
                else:
                    new_cols.append(rc)
        else:
            new_cols = list(rel.cols)
        env = {}
        out = []
        nulls = (None,) * len(right.cols)
        for lr in rel.rows:
            matched = False
            for rr in right.rows:
                env["right_row"] = rr
                if need_bool(ev(c, lr, env)) is True:
                    matched = True
                    if kind in ("inner", "left"):
                        out.append(tuple(lr) + tuple(rr))
                    else:
                        break
            if kind == "left" and not matched:
                out.append(tuple(lr) + nulls)
            elif kind == "anti" and not matched:
                out.append(tuple(lr))
            elif kind == "semi" and matched:
                out.append(tuple(lr))
        return Relation(new_cols, out)

    def st_group(self, rel, keys, aggs):
        key_names = [n for n, _ in keys]
        key_exprs = [compile_expr(e if e is not None else ("col", n), {"cols": rel.cols}) for n, e in keys]
        out_names = key_names + [n for n, _ in aggs]
        if len(set(out_names)) != len(out_names):
            raise TallyError("NAME", "duplicate output column")
        agg_exprs = [compile_expr(e, {"cols": rel.cols, "agg": True, "keys": key_names}) for _, e in aggs]
        groups = {}
        order = []
        env = {}
        for r in rel.rows:
            kv = tuple(ev(c, r, env) for c in key_exprs)
            gk = tuple(group_key(v) for v in kv)
            if gk not in groups:
                groups[gk] = (kv, [])
                order.append(gk)
            groups[gk][1].append(r)
        if not keys and not order:
            groups[()] = ((), [])
            order.append(())
        out = []
        for gk in order:
            kv, rows = groups[gk]
            genv = {"group_rows": rows, "key_values": kv}
            vals = [ev(a, None, genv) for a in agg_exprs]
            out.append(tuple(kv) + tuple(vals))
        return Relation(out_names, out)

    def sort_rows(self, rel, keys, rows):
        import functools
        idx = [(rel.index(n), d) for n, d in keys]

        def cmp(a, b):
            for i, d in idx:
                c = sort_key_cmp(a[i], b[i])
                if c:
                    return -c if d else c
            return 0
        return sorted(rows, key=functools.cmp_to_key(cmp))

    def st_sort(self, rel, keys):
        return Relation(rel.cols, self.sort_rows(rel, keys, rel.rows))

    def st_take(self, rel, n, off):
        return Relation(rel.cols, rel.rows[off:off + n] if n >= 0 else [])

    def st_distinct(self, rel, cols):
        idx = [rel.index(c) for c in cols] if cols else list(range(len(rel.cols)))
        seen = set()
        out = []
        for r in rel.rows:
            k = tuple(group_key(r[i]) for i in idx)
            if k not in seen:
                seen.add(k)
                out.append(r)
        return Relation(rel.cols, out)

    def st_append(self, rel, src):
        other = self.source(src)
        if other.cols != rel.cols:
            raise TallyError("NAME", "append needs the same columns")
        return Relation(rel.cols, rel.rows + other.rows)

    def st_window(self, rel, part, order, items):
        pidx = [rel.index(p) for p in part]
        for n, _ in order:
            rel.index(n)
        cols = list(rel.cols)
        compiled = []
        for name, e in items:
            if e[0] != "call" or e[1] not in WINDOW_FUNCS:
                raise TallyError("SYNTAX", "compute needs a window function")
            args = [compile_expr(a, {"cols": rel.cols}) for a in e[2]]
            if name in cols:
                idx = cols.index(name)
            else:
                cols.append(name)
                idx = len(cols) - 1
            compiled.append((idx, e[1], args))
        width = len(cols)
        rows = [list(r) + [None] * (width - len(r)) for r in rel.rows]
        parts = {}
        porder = []
        for i, r in enumerate(rel.rows):
            k = tuple(group_key(r[j]) for j in pidx)
            if k not in parts:
                parts[k] = []
                porder.append(k)
            parts[k].append(i)
        oidx = [(rel.index(n), d) for n, d in order]
        import functools

        def cmp(a, b):
            ra, rb = rel.rows[a], rel.rows[b]
            for i, d in oidx:
                c = sort_key_cmp(ra[i], rb[i])
                if c:
                    return -c if d else c
            return 0
        env = {}
        for k in porder:
            members = sorted(parts[k], key=functools.cmp_to_key(cmp))
            # each window item is computed from the input row values (not earlier items of this stage)
            for idx, fn, args in compiled:
                if fn == "row_number":
                    for pos, ri in enumerate(members):
                        rows[ri][idx] = pos + 1
                elif fn in ("rank", "dense_rank"):
                    rank = dense = 0
                    prev = None
                    for pos, ri in enumerate(members):
                        if prev is None or cmp(prev, ri) != 0:
                            rank = pos + 1
                            dense += 1
                        rows[ri][idx] = rank if fn == "rank" else dense
                        prev = ri
                elif fn == "running_sum":
                    acc = []
                    for ri in members:
                        v = ev(args[0], rel.rows[ri], env)
                        if v is not None:
                            if not is_num(v):
                                raise TallyError("TYPE", "running_sum of non-number")
                            acc.append(v)
                        rows[ri][idx] = aggregate_sum(acc)
                elif fn in ("lag", "lead"):
                    n = args[1][1]
                    for pos, ri in enumerate(members):
                        j = pos - n if fn == "lag" else pos + n
                        rows[ri][idx] = ev(args[0], rel.rows[members[j]], env) if 0 <= j < len(members) else None
                elif fn == "part_sum":
                    acc = []
                    for ri in members:
                        v = ev(args[0], rel.rows[ri], env)
                        if v is not None:
                            if not is_num(v):
                                raise TallyError("TYPE", "part_sum of non-number")
                            acc.append(v)
                    tot = aggregate_sum(acc)
                    for ri in members:
                        rows[ri][idx] = tot
                elif fn == "part_count":
                    for ri in members:
                        rows[ri][idx] = len(members)
        return Relation(cols, [tuple(r) for r in rows])


def aggregate_sum(vals):
    if not vals:
        return None
    if all(typeof(v) == "int" for v in vals):
        return sum(vals)
    s = max(as_dec(v).s for v in vals)
    return Dec(sum(rescale(as_dec(v), s).n for v in vals), s)


# ------------------------------------------------------------------ top level

def format_relation(rel):
    lines = ["|".join(rel.cols)]
    for r in rel.rows:
        lines.append("|".join(fmt_value(v) for v in r))
    return "\n".join(lines) + "\n"


def run_query(text, tables):
    """Return (answer, output_text_or_None)."""
    try:
        lets, main = Parser(lex(text)).program()
        names = [n for n, _ in lets]
        if len(set(names)) != len(names):
            raise TallyError("NAME", "let defined twice")
        for n in names:
            if n in tables:
                raise TallyError("NAME", f"let {n} shadows a table")
        eng = Engine(tables, lets)
        rel = eng.run(main)
        out = format_relation(rel)
        digest = hashlib.sha256(out.encode("utf-8")).hexdigest()[:16]
        return f"{len(rel.rows)}:{digest}", out
    except TallyError as e:
        if e.kind == "DATA":
            raise
        return f"ERROR {e.kind}", None


def load_tables(folder):
    tables = {}
    for fn in sorted(os.listdir(folder)):
        if fn.endswith(".csv"):
            tables[fn[:-4]] = load_table(os.path.join(folder, fn))
    return tables


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    tables = load_tables(os.path.join(here, "data", "tables"))
    qdir = os.path.join(here, "data", "queries")
    answer = {}
    for fn in sorted(os.listdir(qdir)):
        if fn.endswith(".tq"):
            with open(os.path.join(qdir, fn), encoding="utf-8") as f:
                answer[fn[:-3]], _ = run_query(f.read(), tables)
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
