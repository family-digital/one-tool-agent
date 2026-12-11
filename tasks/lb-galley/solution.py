"""Reference implementation of GALLEY (data/SPEC.md).

Run from the task folder:  python -I solution.py   -> one JSON line, one key per input.
make_data.py imports this module to produce the examples' listings.
"""
import hashlib
import json
import os
import re

DEFAULTS = {"width": 3600, "lines": 36, "indent": 150, "space": 65, "space-min": 50, "space-max": 105,
            "list-indent": 120, "code-width": 45, "hyphen-before": 2, "hyphen-after": 3}


class Fonts:
    def __init__(self, metrics_text, hyphens_text):
        self.w = {"R": {}, "B": {}, "I": {}}
        self.kern = {"R": {}, "B": {}, "I": {}}
        for line in metrics_text.split("\n"):
            t = line.split()
            if not t or line.startswith("%%"):
                continue
            if t[0] == "KERN":
                self.kern[t[1]][t[2]] = int(t[3])
            elif len(t) == 4:
                for st, v in zip("RBI", t[1:]):
                    self.w[st][t[0]] = int(v)
        self.dict = {}
        for line in hyphens_text.split("\n"):
            line = line.strip()
            if not line:
                continue
            word = line.replace("-", "")
            pts = []
            n = 0
            for ch in line:
                if ch == "-":
                    pts.append(n)
                else:
                    n += 1
            self.dict[word] = pts


# glyph: (kind, value, style); kinds: c (ordinary char), em, nb, soft, ref, hy (added hyphen)

def is_letter(g):
    return g[0] == "c" and ("a" <= g[1] <= "z" or "A" <= g[1] <= "Z")


def glyph_width(g, fonts, cfg):
    k = g[0]
    if k in ("c", "hy"):
        return fonts.w[g[2]][g[1]]
    if k == "em":
        return fonts.w[g[2]]["--"]
    if k == "nb":
        return cfg["space"]
    if k == "soft":
        return 0
    if k == "ref":
        return sum(fonts.w["R"][ch] for ch in "[" + str(g[1]) + "]")
    raise AssertionError(k)


def run_width(glyphs, fonts, cfg):
    w = 0
    for i, g in enumerate(glyphs):
        w += glyph_width(g, fonts, cfg)
        if i > 0:
            a = glyphs[i - 1]
            if a[0] == "c" and g[0] == "c" and a[2] == g[2]:
                w += fonts.kern[g[2]].get(a[1] + g[1], 0)
    return w


def glyph_text(g):
    k = g[0]
    if k in ("c", "hy"):
        return g[1]
    if k == "em":
        return "--"
    if k == "nb":
        return "~"
    if k == "soft":
        return ""
    if k == "ref":
        return f"[{g[1]}]"
    raise AssertionError(k)


def parse_inline(text, heading, fnums):
    """Return a list of words (lists of glyphs)."""
    words = []
    cur = []
    bold = italic = False
    i = 0
    n = len(text)

    def style():
        if heading or bold:
            return "B"
        return "I" if italic else "R"
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n and text[i + 1] in "*_~\\[-":
            nxt = text[i + 1]
            if nxt == "-":
                cur.append(("soft", None, style()))
            else:
                cur.append(("c", nxt, style()))
            i += 2
            continue
        if c == "*" and not heading:
            bold = not bold
            i += 1
            continue
        if c == "_" and not heading:
            italic = not italic
            i += 1
            continue
        if c == "~":
            cur.append(("nb", None, style()))
            i += 1
            continue
        if c == "-" and i + 1 < n and text[i + 1] == "-":
            cur.append(("em", None, style()))
            i += 2
            continue
        if c == "[" and i + 1 < n and text[i + 1] == "^":
            m = re.match(r"\[\^([A-Za-z0-9]+)\]", text[i:])
            if m:
                cur.append(("ref", fnums[m.group(1)], "R"))
                i += m.end()
                continue
        if c == " ":
            if cur:
                words.append(cur)
                cur = []
            i += 1
            continue
        cur.append(("c", c, style()))
        i += 1
    if cur:
        words.append(cur)
    return words


def break_points(word, fonts, cfg):
    """List of (first_end, second_start, add_hyphen) in word coordinates, sorted by second_start."""
    pts = []
    n = len(word)
    for j, g in enumerate(word):
        if g[0] == "c" and g[1] == "-":
            if any(is_letter(x) for x in word[:j]) and any(is_letter(x) for x in word[j + 1:]):
                pts.append((j + 1, j + 1, False))
        elif g[0] == "em":
            if j < n - 1:
                pts.append((j + 1, j + 1, False))
        elif g[0] == "soft":
            pts.append((j, j + 1, True))
    plain = not any((g[0] == "c" and g[1] == "-") or g[0] in ("em", "soft", "nb") for g in word)
    if plain:
        a = 0
        while a < n and not is_letter(word[a]):
            a += 1
        b = n
        while b > a and not is_letter(word[b - 1]):
            b -= 1
        core = word[a:b]
        if core and all(is_letter(g) for g in core) and "a" <= core[0][1] <= "z":
            key = "".join(g[1] for g in core).lower()
            if key in fonts.dict:
                L = len(core)
                for j in fonts.dict[key]:
                    if j >= cfg["hyphen-before"] and L - j >= cfg["hyphen-after"]:
                        pts.append((a + j, a + j, True))
    pts.sort(key=lambda p: p[1])
    return pts


class Piece:
    def __init__(self, word, start, end, hyphen, fonts, cfg):
        self.word = word
        self.start = start
        self.end = end
        self.hyphen = hyphen
        glyphs = word.glyphs[start:end]
        self.width = run_width(glyphs, fonts, cfg)
        if hyphen:
            self.width += fonts.w[glyphs[-1][2]]["-"]
        self.text = "".join(glyph_text(g) for g in glyphs) + ("-" if hyphen else "")


class Word:
    def __init__(self, glyphs, fonts, cfg):
        self.glyphs = glyphs
        self.points = break_points(glyphs, fonts, cfg)


def split_options(piece, fonts, cfg):
    """Break options for a piece (a word suffix): list of (first Piece, (start of rest)), furthest last."""
    opts = []
    for (fe, ss, add) in piece.word.points:
        if fe > piece.start and ss < piece.end and ss > piece.start:
            first = Piece(piece.word, piece.start, fe, add, fonts, cfg)
            opts.append((first, ss))
    return opts


class Line:
    def __init__(self, kind, x, pieces, gaps, text, overfull=False):
        self.kind = kind
        self.x = x
        self.pieces = pieces
        self.gaps = gaps
        self.text = text
        self.overfull = overfull
        self.refs = []


def break_paragraph(words, first_a, first_x, a, x, kind_first, kind_rest, fonts, cfg):
    words = [Word(w, fonts, cfg) for w in words]
    queue = [Piece(w, 0, len(w.glyphs), False, fonts, cfg) for w in words]
    lines = []
    qi = 0
    pending = None
    first = True
    smin, smax = cfg["space-min"], cfg["space-max"]
    while pending is not None or qi < len(queue):
        A = first_a if first else a
        X = first_x if first else x
        if pending is not None:
            p = pending
            pending = None
        else:
            p = queue[qi]
            qi += 1
        line = [p]
        overfull = False
        done = False
        if p.width > A:
            fits = [(f, ss) for (f, ss) in split_options(p, fonts, cfg) if f.width <= A]
            if fits:
                f, ss = fits[-1]
                line = [f]
                pending = Piece(p.word, ss, p.end, False, fonts, cfg)
            else:
                overfull = True
            done = True
        if not done:
            so_far = p.width
            while qi < len(queue) and so_far + smin + queue[qi].width <= A:
                so_far += smin + queue[qi].width
                line.append(queue[qi])
                qi += 1
            if qi < len(queue):
                nxt = queue[qi]
                g = len(line) - 1
                w = sum(pc.width for pc in line)
                if not (g >= 1 and A - w <= g * smax):
                    fits = [(f, ss) for (f, ss) in split_options(nxt, fonts, cfg) if so_far + smin + f.width <= A]
                    if fits:
                        f, ss = fits[-1]
                        line.append(f)
                        qi += 1
                        pending = Piece(nxt.word, ss, nxt.end, False, fonts, cfg)
        last = pending is None and qi >= len(queue)
        w = sum(pc.width for pc in line)
        g = len(line) - 1
        if g == 0:
            gaps = []
        elif last and w + g * cfg["space"] <= A:
            gaps = [cfg["space"]] * g
        else:
            T = A - w
            gaps = [T // g + (1 if i < T % g else 0) for i in range(g)]
        ln = Line(kind_first if first else kind_rest, X, line, gaps, " ".join(pc.text for pc in line), overfull)
        ln.refs = [gl[1] for pc in line for gl in pc.word.glyphs[pc.start:pc.end] if gl[0] == "ref"]
        lines.append(ln)
        first = False
    return lines


def break_heading(words, kind, fonts, cfg):
    W = cfg["width"]
    sp = cfg["space"]
    pieces = [Piece(Word(w, fonts, cfg), 0, len(w), False, fonts, cfg) for w in words]
    lines = []
    i = 0
    while i < len(pieces):
        line = [pieces[i]]
        so_far = pieces[i].width
        i += 1
        while i < len(pieces) and so_far + sp + pieces[i].width <= W:
            so_far += sp + pieces[i].width
            line.append(pieces[i])
            i += 1
        lines.append(Line(kind, 0, line, [sp] * (len(line) - 1), " ".join(p.text for p in line),
                          overfull=len(line) == 1 and line[0].width > W))
    return lines


# ------------------------------------------------------------------ manuscript

def parse_manuscript(text):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    cfg = dict(DEFAULTS)
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.strip() == "":
            i += 1
            continue
        m = re.match(r"@set (\S+) (\d+)\s*$", ln)
        if m:
            if m.group(1) not in cfg:
                raise ValueError(f"unknown setting {m.group(1)}")
            cfg[m.group(1)] = int(m.group(2))
            i += 1
            continue
        break
    blocks = []
    cur = []
    while i < len(lines):
        ln = lines[i]
        if not cur and ln == "```":
            code = []
            i += 1
            while lines[i] != "```":
                code.append(lines[i].rstrip(" "))
                i += 1
            blocks.append(("code", code))
            i += 1
            continue
        if ln.strip() == "":
            if cur:
                blocks.append(("text", cur))
                cur = []
            i += 1
            continue
        cur.append(ln)
        i += 1
    if cur:
        blocks.append(("text", cur))
    flow = []
    footdefs = {}
    for kind, content in blocks:
        if kind == "code":
            flow.append({"kind": "code", "code": content})
            continue
        first = content[0]
        if first.startswith("# "):
            flow.append({"kind": "h1", "text": " ".join([first[2:]] + content[1:])})
        elif first.startswith("## "):
            flow.append({"kind": "h2", "text": " ".join([first[3:]] + content[1:])})
        elif first.startswith("- "):
            items = []
            for ln in content:
                if ln.startswith("- "):
                    items.append([ln[2:]])
                else:
                    items[-1].append(ln)
            for it in items:
                flow.append({"kind": "item", "text": " ".join(it)})
        elif re.match(r"\[\^[A-Za-z0-9]+\]: ", first):
            m = re.match(r"\[\^([A-Za-z0-9]+)\]: ", first)
            footdefs[m.group(1)] = " ".join([first[m.end():]] + content[1:])
        elif first == "@page" and len(content) == 1:
            flow.append({"kind": "page"})
        else:
            flow.append({"kind": "para", "text": " ".join(content)})
    return cfg, flow, footdefs


def typeset(text, fonts):
    cfg, flow, footdefs = parse_manuscript(text)
    W = cfg["width"]
    L = cfg["lines"]
    # footnote numbering by first reference in the flow
    fnums = {}
    for b in flow:
        if "text" in b:
            for m in re.finditer(r"(?<!\\)\[\^([A-Za-z0-9]+)\]", b["text"]):
                if m.group(1) not in fnums:
                    fnums[m.group(1)] = len(fnums) + 1
    foot_lines = {}
    for label, n in fnums.items():
        words = [[("c", ch, "R") for ch in f"{n}."]] + parse_inline(footdefs[label], False, fnums)
        foot_lines[n] = break_paragraph(words, W, 0, W, 0, "N", "N", fonts, cfg)
    # break every flow block into lines
    prev = None
    for b in flow:
        k = b["kind"]
        if k in ("h1", "h2"):
            b["lines"] = break_heading(parse_inline(b["text"], True, fnums), k.upper(), fonts, cfg)
        elif k == "para":
            words = parse_inline(b["text"], False, fnums)
            if prev == "para":
                b["lines"] = break_paragraph(words, W - cfg["indent"], cfg["indent"], W, 0, "P", "P", fonts, cfg)
            else:
                b["lines"] = break_paragraph(words, W, 0, W, 0, "P", "P", fonts, cfg)
        elif k == "item":
            li = cfg["list-indent"]
            b["lines"] = break_paragraph(parse_inline(b["text"], False, fnums), W - li, li, W - li, li, "I1", "I",
                                         fonts, cfg)
        elif k == "code":
            m = W // cfg["code-width"]
            out = []
            for cl in b["code"]:
                chunks = [cl[j:j + m] for j in range(0, len(cl), m)] or [""]
                for ch in chunks:
                    out.append(Line("C", 0, [], None, ch))
            b["lines"] = out
        prev = k
    pag = Paginator(cfg, foot_lines)
    for idx, b in enumerate(flow):
        k = b["kind"]
        nxt = flow[idx + 1] if idx + 1 < len(flow) else None
        if k == "page":
            if pag.has_content():
                pag.new_page()
        elif k == "h1":
            if pag.has_content():
                pag.new_page()
            for ln in b["lines"]:
                pag.place(ln)
            pag.chapter(b["lines"])
        elif k == "h2":
            pag.place_h2(b, nxt)
        elif k in ("para", "item"):
            pag.place_para(b["lines"])
        elif k == "code":
            pag.place_code(b["lines"])
    pag.finish()
    listing = pag.render()
    return len(pag.pages), listing


class Paginator:
    def __init__(self, cfg, foot_lines):
        self.cfg = cfg
        self.L = cfg["lines"]
        self.foot_lines = foot_lines
        self.pages = []
        self.cur = None
        self.heading_text = ""
        self.start_page()

    def start_page(self):
        n = len(self.pages) + 1
        b0 = 1 if n == 1 else 2
        self.cur = {"n": n, "b0": b0, "cursor": b0, "body": {}, "fns": [], "content": False, "header": None}
        self.pages.append(self.cur)

    def new_page(self):
        self.finish_page()
        self.start_page()

    def finish_page(self):
        self.cur["header"] = self.heading_text

    def finish(self):
        self.finish_page()

    def has_content(self):
        return self.cur["content"]

    def chapter(self, lines):
        self.heading_text = " ".join(ln.text for ln in lines)
        self.cur["header"] = self.heading_text

    def foot_area(self, fns):
        if not fns:
            return 0
        return 1 + sum(len(self.foot_lines[n]) for n in fns)

    def fit(self, lines, state=None):
        st = state or self.cur
        fns = list(st["fns"])
        cursor = st["cursor"]
        k = 0
        for ln in lines:
            new = fns + [r for r in ln.refs if r not in fns]
            if cursor + k + self.foot_area(new) <= self.L - 1:
                k += 1
                fns = new
            else:
                break
        return k

    def place(self, ln):
        c = self.cur
        c["body"][c["cursor"]] = ln
        c["cursor"] += 1
        c["content"] = True
        for r in ln.refs:
            if r not in c["fns"]:
                c["fns"].append(r)

    def para_k(self, n, i, f, content):
        """Number of lines rule 7.2 places on the current page (0 = new page first)."""
        if f == n - i:
            return f
        for k in range(f, 0, -1):
            if (k >= 2 or i > 0) and n - i - k >= 2:
                return k
        if not content:
            return f
        return 0

    def place_para(self, lines):
        n = len(lines)
        i = 0
        while i < n:
            rest = lines[i:]
            f = self.fit(rest)
            k = self.para_k(n, i, f, self.cur["content"])
            for ln in rest[:k]:
                self.place(ln)
            i += k
            if i < n:
                self.new_page()

    def place_code(self, lines):
        for ln in lines:
            if self.fit([ln]) == 0:
                self.new_page()
            self.place(ln)

    def place_h2(self, b, nxt):
        hl = b["lines"]
        c = self.cur
        if not c["content"]:
            for ln in hl:
                self.place(ln)
            return
        # tentative placement
        saved = (c["cursor"], dict(c["body"]), list(c["fns"]), c["content"])
        ok = True
        c["body"][c["cursor"]] = None  # empty slot
        c["cursor"] += 1
        if self.fit(hl) < len(hl):
            ok = False
        else:
            for ln in hl:
                self.place(ln)
            if nxt is not None and nxt["kind"] in ("para", "item", "code"):
                nl = nxt["lines"]
                f = self.fit(nl)
                if nxt["kind"] == "code":
                    k = min(f, 1) if f else 0
                else:
                    k = self.para_k(len(nl), 0, f, True)
                if k == 0:
                    ok = False
        if not ok:
            c["cursor"], c["body"], c["fns"], c["content"] = saved[0], saved[1], saved[2], saved[3]
            self.new_page()
            for ln in hl:
                self.place(ln)

    def render(self):
        out = []
        L = self.L
        wd = 3 if L >= 100 else 2
        for pg in self.pages:
            out.append(f"=== page {pg['n']} ===\n")
            foot = []
            if pg["fns"]:
                foot.append(("S", None))
                for nfn in pg["fns"]:
                    for ln in self.foot_lines[nfn]:
                        foot.append(("N", ln))
            fstart = L - len(foot)
            for s in range(1, L + 1):
                ss = f"{s:0{wd}d}"
                if s == L:
                    out.append(f"{ss}|FT|0|-|{pg['n']}\n")
                elif s == 1 and pg["n"] >= 2:
                    out.append(f"{ss}|HD|0|-|{pg['header']}\n")
                elif s >= fstart:
                    kind, ln = foot[s - fstart]
                    if kind == "S":
                        out.append(f"{ss}|S|0|-|\n")
                    else:
                        out.append(fmt_line(ss, ln))
                elif s in pg["body"] and pg["body"][s] is not None:
                    out.append(fmt_line(ss, pg["body"][s]))
                else:
                    out.append(f"{ss}|E|0|-|\n")
        return "".join(out)


def fmt_line(ss, ln):
    kind = ln.kind + ("!" if ln.overfull else "")
    gaps = ",".join(str(g) for g in ln.gaps) if ln.gaps else "-"
    return f"{ss}|{kind}|{ln.x}|{gaps}|{ln.text}\n"


def load_fonts(fdir):
    with open(os.path.join(fdir, "metrics.txt"), encoding="utf-8") as f:
        m = f.read()
    with open(os.path.join(fdir, "hyphens.txt"), encoding="utf-8") as f:
        h = f.read()
    return Fonts(m, h)


def run_input(path, fonts):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    pages, listing = typeset(text, fonts)
    return f"{pages}:{hashlib.sha256(listing.encode()).hexdigest()[:16]}", listing


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    fonts = load_fonts(os.path.join(here, "data", "fonts"))
    idir = os.path.join(here, "data", "inputs")
    answer = {}
    for fn in sorted(os.listdir(idir)):
        if fn.endswith(".gly"):
            answer[fn[:-4]], _ = run_input(os.path.join(idir, fn), fonts)
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
