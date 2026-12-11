"""A second, independently structured implementation of GALLEY, written from data/SPEC.md, plus
property checks on the reference listings. Compares listings byte for byte with solution.py.
Run from the task folder: python -I check_ref.py

Differences on purpose: words are kept as (text, style, kind) atoms with a separate index of
break options; widths are computed by a kerning-aware fold; pagination keeps an explicit array
of slots per page and re-simulates placement by copying page state."""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_fonts():
    W = {}
    K = {}
    for raw in open(os.path.join(HERE, "data", "fonts", "metrics.txt")).read().splitlines():
        if raw.startswith("%%") or not raw.strip():
            continue
        f = raw.split()
        if f[0] == "KERN":
            K[(f[1], f[2][0], f[2][1])] = int(f[3])
        else:
            W[("R", f[0])], W[("B", f[0])], W[("I", f[0])] = int(f[1]), int(f[2]), int(f[3])
    H = {}
    for raw in open(os.path.join(HERE, "data", "fonts", "hyphens.txt")).read().split():
        letters = 0
        pts = set()
        for ch in raw:
            if ch == "-":
                pts.add(letters)
            else:
                letters += 1
        H[raw.replace("-", "")] = pts
    return W, K, H


W, K, H = load_fonts()
ESC = set("*_~\\[")


def atoms_of(text, heading):
    """Split text into words; each word is a list of atoms (kind, ch, style)."""
    words, word = [], []
    b = it = False
    pos = 0
    while pos < len(text):
        ch = text[pos]
        sty = "B" if (heading or b) else ("I" if it else "R")
        two = text[pos:pos + 2]
        if ch == "\\" and pos + 1 < len(text) and (text[pos + 1] in ESC or text[pos + 1] == "-"):
            word.append(("soft", "", sty) if text[pos + 1] == "-" else ("ch", text[pos + 1], sty))
            pos += 2
        elif ch == "*" and not heading:
            b = not b
            pos += 1
        elif ch == "_" and not heading:
            it = not it
            pos += 1
        elif ch == "~":
            word.append(("nbsp", "~", sty))
            pos += 1
        elif two == "--":
            word.append(("dash", "--", sty))
            pos += 2
        elif two == "[^" and re.match(r"\[\^[A-Za-z0-9]+\]", text[pos:]):
            m = re.match(r"\[\^([A-Za-z0-9]+)\]", text[pos:])
            word.append(("ref", m.group(1), "R"))
            pos += m.end()
        elif ch == " ":
            if word:
                words.append(word)
            word = []
            pos += 1
        else:
            word.append(("ch", ch, sty))
            pos += 1
    if word:
        words.append(word)
    return words


class Ctx:
    def __init__(self, cfg, nums):
        self.cfg = cfg
        self.nums = nums

    def aw(self, a):
        k, c, s = a
        if k == "ch":
            return W[(s, c)]
        if k == "dash":
            return W[(s, "--")]
        if k == "nbsp":
            return self.cfg["space"]
        if k == "soft":
            return 0
        if k == "ref":
            return sum(W[("R", x)] for x in "[" + str(self.nums[c]) + "]")

    def width(self, atoms):
        tot = 0
        prev = None
        for a in atoms:
            tot += self.aw(a)
            if prev and prev[0] == "ch" and a[0] == "ch" and prev[2] == a[2]:
                tot += K.get((a[2], prev[1], a[1]), 0)
            prev = a
        return tot

    def render(self, atoms):
        out = ""
        for k, c, s in atoms:
            out += {"ch": c, "dash": "--", "nbsp": "~", "soft": "", "ref": "[%d]" % self.nums.get(c, 0)}[k]
        return out

    def options(self, word):
        """dict position -> (end_of_first, start_of_second, hyphen?)."""
        isl = [a[0] == "ch" and a[1].isascii() and a[1].isalpha() for a in word]
        opts = {}
        for j, a in enumerate(word):
            if a[0] == "ch" and a[1] == "-" and any(isl[:j]) and any(isl[j + 1:]):
                opts[j + 1] = (j + 1, False)
            if a[0] == "dash" and j + 1 < len(word):
                opts[j + 1] = (j + 1, False)
            if a[0] == "soft":
                opts[j + 1] = (j, True)
        special = any((a[0] == "ch" and a[1] == "-") or a[0] in ("dash", "soft", "nbsp") for a in word)
        if not special:
            lo, hi = 0, len(word)
            while lo < hi and not isl[lo]:
                lo += 1
            while hi > lo and not isl[hi - 1]:
                hi -= 1
            core = word[lo:hi]
            if core and all(isl[lo:hi]) and core[0][1].islower():
                key = "".join(a[1] for a in core).lower()
                for j in H.get(key, ()):
                    if j >= self.cfg["hyphen-before"] and len(core) - j >= self.cfg["hyphen-after"]:
                        opts[lo + j] = (lo + j, True)
        return opts  # key: start of second piece

    def first_piece(self, word, a, end, hyph):
        atoms = word[a:end]
        wdt = self.width(atoms)
        txt = self.render(atoms)
        if hyph:
            wdt += W[(atoms[-1][2], "-")]
            txt += "-"
        return wdt, txt


def lines_of(words, ctx, firstA, firstX, A, X, k1, k2):
    cfg = ctx.cfg
    pieces = [(w, 0, ctx.options(w)) for w in words]  # (word, start, options)
    out = []
    idx = 0
    carry = None
    first = True
    while carry is not None or idx < len(pieces):
        avail = firstA if first else A
        xo = firstX if first else X
        if carry is not None:
            cur, carry = carry, None
        else:
            cur = pieces[idx]
            idx += 1
        w0, s0, o0 = cur
        cw = ctx.width(w0[s0:])
        line = []
        over = False
        if cw > avail:
            best = None
            for ss in sorted(o0):
                fe, hy = o0[ss]
                if fe > s0 and ss > s0 and ss < len(w0):
                    fw, ft = ctx.first_piece(w0, s0, fe, hy)
                    if fw <= avail:
                        best = (fw, ft, ss)
            if best:
                line = [(best[0], best[1])]
                carry = (w0, best[2], o0)
            else:
                line = [(cw, ctx.render(w0[s0:]))]
                over = True
        else:
            line = [(cw, ctx.render(w0[s0:]))]
            total = cw
            while idx < len(pieces) and total + cfg["space-min"] + ctx.width(pieces[idx][0]) <= avail:
                total += cfg["space-min"] + ctx.width(pieces[idx][0])
                line.append((ctx.width(pieces[idx][0]), ctx.render(pieces[idx][0])))
                idx += 1
            if idx < len(pieces):
                gaps = len(line) - 1
                sumw = sum(x[0] for x in line)
                loose = not (gaps >= 1 and avail - sumw <= gaps * cfg["space-max"])
                if loose:
                    nw, _, no = pieces[idx]
                    best = None
                    for ss in sorted(no):
                        fe, hy = no[ss]
                        if fe > 0 and ss < len(nw):
                            fw, ft = ctx.first_piece(nw, 0, fe, hy)
                            if total + cfg["space-min"] + fw <= avail:
                                best = (fw, ft, ss)
                    if best:
                        line.append((best[0], best[1]))
                        carry = (nw, best[2], no)
                        idx += 1
        is_last = carry is None and idx >= len(pieces)
        sumw = sum(x[0] for x in line)
        g = len(line) - 1
        if g == 0:
            gl = []
        elif is_last and sumw + g * cfg["space"] <= avail:
            gl = [cfg["space"]] * g
        else:
            T = avail - sumw
            gl = [T // g + (1 if j < T % g else 0) for j in range(g)]
        refs = []
        for (wd, tx) in line:
            refs += [int(m) for m in re.findall(r"\[(\d+)\]", tx)]
        out.append({"kind": k1 if first else k2, "x": xo, "gaps": gl, "text": " ".join(t for _, t in line),
                    "over": over, "refs": refs})
        first = False
    return out


def heading_lines(words, ctx, kind):
    sp = ctx.cfg["space"]
    out = []
    i = 0
    while i < len(words):
        cur = [words[i]]
        tot = ctx.width(words[i])
        i += 1
        while i < len(words) and tot + sp + ctx.width(words[i]) <= ctx.cfg["width"]:
            tot += sp + ctx.width(words[i])
            cur.append(words[i])
            i += 1
        out.append({"kind": kind, "x": 0, "gaps": [sp] * (len(cur) - 1), "text": " ".join(ctx.render(w) for w in cur),
                    "over": len(cur) == 1 and tot > ctx.cfg["width"], "refs": []})
    return out


def typeset(src):
    rows = src.split("\n")
    if rows[-1] == "":
        rows = rows[:-1]
    cfg = {"width": 3600, "lines": 36, "indent": 150, "space": 65, "space-min": 50, "space-max": 105,
           "list-indent": 120, "code-width": 45, "hyphen-before": 2, "hyphen-after": 3}
    r = 0
    while r < len(rows) and (not rows[r].strip() or rows[r].startswith("@set ")):
        if rows[r].strip():
            _, k, v = rows[r].split()
            cfg[k] = int(v)
        r += 1
    blocks = []
    buf = []
    while r < len(rows):
        if rows[r] == "```" and not buf:
            end = rows.index("```", r + 1)
            blocks.append(("code", [x.rstrip(" ") for x in rows[r + 1:end]]))
            r = end + 1
            continue
        if rows[r].strip():
            buf.append(rows[r])
        elif buf:
            blocks.append(("txt", buf))
            buf = []
        r += 1
    if buf:
        blocks.append(("txt", buf))
    flow, notes = [], {}
    for kind, b in blocks:
        if kind == "code":
            flow.append(["code", b])
        elif b[0].startswith("# "):
            flow.append(["h1", " ".join([b[0][2:]] + b[1:])])
        elif b[0].startswith("## "):
            flow.append(["h2", " ".join([b[0][3:]] + b[1:])])
        elif b[0].startswith("- "):
            items = []
            for ln in b:
                if ln.startswith("- "):
                    items.append(ln[2:])
                else:
                    items[-1] += " " + ln
            flow += [["item", t] for t in items]
        elif re.match(r"\[\^([A-Za-z0-9]+)\]: ", b[0]):
            m = re.match(r"\[\^([A-Za-z0-9]+)\]: ", b[0])
            notes[m.group(1)] = " ".join([b[0][m.end():]] + b[1:])
        elif b == ["@page"]:
            flow.append(["page", None])
        else:
            flow.append(["para", " ".join(b)])
    nums = {}
    for kind, t in flow:
        if kind in ("para", "item"):
            for w in atoms_of(t, False):
                for a in w:
                    if a[0] == "ref" and a[1] not in nums:
                        nums[a[1]] = len(nums) + 1
    ctx = Ctx(cfg, nums)
    Wd = cfg["width"]
    fnl = {}
    for lab, n in nums.items():
        words = [[("ch", c, "R") for c in f"{n}."]] + atoms_of(notes[lab], False)
        fnl[n] = lines_of(words, ctx, Wd, 0, Wd, 0, "N", "N")
    prevk = None
    for blk in flow:
        kind = blk[0]
        if kind == "para":
            ind = cfg["indent"] if prevk == "para" else 0
            blk.append(lines_of(atoms_of(blk[1], False), ctx, Wd - ind, ind, Wd, 0, "P", "P"))
        elif kind == "item":
            li = cfg["list-indent"]
            blk.append(lines_of(atoms_of(blk[1], False), ctx, Wd - li, li, Wd - li, li, "I1", "I"))
        elif kind in ("h1", "h2"):
            blk.append(heading_lines(atoms_of(blk[1], True), ctx, kind.upper()))
        elif kind == "code":
            m = Wd // cfg["code-width"]
            ls = []
            for c in blk[1]:
                for j in range(0, max(len(c), 1), m):
                    ls.append({"kind": "C", "x": 0, "gaps": None, "text": c[j:j + m], "over": False, "refs": []})
            blk.append(ls)
        else:
            blk.append([])
        prevk = kind
    # pagination with explicit slot arrays
    L = cfg["lines"]
    pages = []

    def newpage():
        pages.append({"slots": [None] * (L + 1), "cur": 1 if not pages else 2, "notes": [], "has": False,
                      "head": None})
    newpage()

    def farea(notes_):
        return (1 + sum(len(fnl[n]) for n in notes_)) if notes_ else 0

    def nfit(lines, pg):
        notes_ = list(pg["notes"])
        k = 0
        for ln in lines:
            trial = notes_ + [x for x in ln["refs"] if x not in notes_]
            if pg["cur"] + k > L - 1 - farea(trial):
                break
            notes_ = trial
            k += 1
        return k

    def put(ln):
        pg = pages[-1]
        pg["slots"][pg["cur"]] = ln
        pg["cur"] += 1
        pg["has"] = True
        for x in ln["refs"]:
            if x not in pg["notes"]:
                pg["notes"].append(x)

    def choose(n, i, f, has):
        if f == n - i:
            return f
        for k in range(f, 0, -1):
            if (k >= 2 or i > 0) and n - i - k >= 2:
                return k
        return 0 if has else f

    chapter = ""
    for bi, blk in enumerate(flow):
        kind, lines = blk[0], blk[2]
        pg = pages[-1]
        if kind == "page":
            if pg["has"]:
                pg["head"] = chapter
                newpage()
        elif kind == "h1":
            if pg["has"]:
                pg["head"] = chapter
                newpage()
            for ln in lines:
                put(ln)
            chapter = " ".join(l["text"] for l in lines)
        elif kind == "h2":
            nxt = flow[bi + 1] if bi + 1 < len(flow) else None
            if pg["has"]:
                import copy
                trial = copy.deepcopy(pg)
                trial["cur"] += 1
                good = nfit(lines, trial) == len(lines)
                if good:
                    for ln in lines:
                        trial["slots"][trial["cur"]] = ln
                        trial["cur"] += 1
                    if nxt and nxt[0] in ("para", "item", "code"):
                        f = nfit(nxt[2], trial)
                        k = (1 if f else 0) if nxt[0] == "code" else choose(len(nxt[2]), 0, f, True)
                        good = k > 0
                if good:
                    pg["cur"] += 1  # empty slot
                    for ln in lines:
                        put(ln)
                else:
                    pg["head"] = chapter
                    newpage()
                    for ln in lines:
                        put(ln)
            else:
                for ln in lines:
                    put(ln)
        elif kind in ("para", "item"):
            i = 0
            n = len(lines)
            while i < n:
                pg = pages[-1]
                f = nfit(lines[i:], pg)
                k = choose(n, i, f, pg["has"])
                for ln in lines[i:i + k]:
                    put(ln)
                i += k
                if i < n:
                    pg["head"] = chapter
                    newpage()
        elif kind == "code":
            for ln in lines:
                if nfit([ln], pages[-1]) == 0:
                    pages[-1]["head"] = chapter
                    newpage()
                put(ln)
    pages[-1]["head"] = chapter
    out = []
    wd = 3 if L >= 100 else 2

    def fmt(s, ln):
        g = ",".join(map(str, ln["gaps"])) if ln["gaps"] else "-"
        return f"{s:0{wd}d}|{ln['kind']}{'!' if ln['over'] else ''}|{ln['x']}|{g}|{ln['text']}\n"
    for pn, pg in enumerate(pages, start=1):
        out.append(f"=== page {pn} ===\n")
        bottom = []
        if pg["notes"]:
            bottom.append("S")
            for n in pg["notes"]:
                bottom += fnl[n]
        for s in range(1, L + 1):
            if s == L:
                out.append(f"{s:0{wd}d}|FT|0|-|{pn}\n")
            elif s == 1 and pn > 1:
                out.append(f"{s:0{wd}d}|HD|0|-|{pg['head']}\n")
            elif s >= L - len(bottom):
                item = bottom[s - (L - len(bottom))]
                out.append(f"{s:0{wd}d}|S|0|-|\n" if item == "S" else fmt(s, item))
            elif pg["slots"][s] is not None:
                out.append(fmt(s, pg["slots"][s]))
            else:
                out.append(f"{s:0{wd}d}|E|0|-|\n")
    return len(pages), "".join(out)


def properties(listing, src):
    """Checks that hold for any correct listing, independent of how it was produced."""
    problems = []
    pages = listing.split("=== page ")[1:]
    L = len(pages[0].splitlines()) - 1
    for p in pages:
        rows = p.splitlines()[1:]
        if len(rows) != L:
            problems.append("slot count")
        refs = set(int(x) for r in rows if r.split("|")[1] in ("P", "I1", "I") for x in re.findall(r"\[(\d+)\]", r))
        notes = set()
        for r in rows:
            if r.split("|")[1] == "N":
                m = re.match(r"(\d+)\. ", r.split("|", 4)[4])
                if m:
                    notes.add(int(m.group(1)))
        if not notes <= refs:
            problems.append(f"footnote without its reference on the page: {notes - refs}")
        for r in rows:
            f = r.split("|", 4)
            if f[1] in ("P", "I1", "I", "N") and f[3] != "-":
                gaps = list(map(int, f[3].split(",")))
                if max(gaps) - min(gaps) > 1 and len(set(gaps)) != 1:
                    problems.append("uneven gaps")
                if gaps != sorted(gaps, reverse=True):
                    problems.append("gaps not left-heavy")
    return problems


def E(a, b, L):
    return "".join(f"{s:02d}|E|0|-|\n" for s in range(a, b + 1))


X2 = "xxxxx xxxxx"
# Hand-worked cases. Widths from metrics.txt: x=55 (so xxxxx=275), [=36 1=58 ]=39 (ref [1]=133),
# "1."=58+28-2(kern)=84, Today=305-9(kern To)=296, typography=539-1(kern ty)=538, typog-=261+38=299,
# ty-=126, pog-=211, raphy=277, to.=113, rhythmically=606 (not in the dictionary).
HAND = [
    ("hyphen and justify",
     "@set width 700\n@set lines 8\n\nToday typography to.\n",
     "=== page 1 ===\n01|P|0|105|Today typog-\n02|P|0|65|raphy to.\n" + E(3, 7, 8) + "08|FT|0|-|1\n"),
    ("hyphenate to fit twice, overfull",
     "@set width 298\n@set lines 8\n\ntypography Today rhythmically\n",
     "=== page 1 ===\n01|P|0|-|ty-\n02|P|0|-|pog-\n03|P|0|-|raphy\n04|P|0|-|Today\n05|P!|0|-|rhythmically\n"
     + E(6, 7, 8) + "08|FT|0|-|1\n"),
    ("footnote pushes its line to the next page",
     "@set width 600\n@set lines 8\n@set indent 0\n\nxxxxx xxxxx xxxxx xxxxx\n\n"
     "xxxxx xxxxx xxxxx xxxxx xxxxx x[^a] xxxxx xxxxx xxxxx xxxxx\n\n[^a]: xxxxx xxxxx xxxxx\n",
     "=== page 1 ===\n" + "".join(f"{s:02d}|P|0|50|{X2}\n" for s in range(1, 5)) + E(5, 7, 8) + "08|FT|0|-|1\n"
     "=== page 2 ===\n01|HD|0|-|\n02|P|0|137|xxxxx x[1]\n03|P|0|50|" + X2 + "\n04|P|0|50|" + X2 + "\n"
     "05|S|0|-|\n06|N|0|241|1. xxxxx\n07|N|0|50|" + X2 + "\n08|FT|0|-|2\n"),
    ("level-2 heading moves with its paragraph",
     "@set width 600\n@set lines 8\n\n# Go\n\n" + " ".join(["xxxxx"] * 8) + "\n\n## Hm\n\n" + " ".join(["xxxxx"] * 6) + "\n",
     "=== page 1 ===\n01|H1|0|-|Go\n" + "".join(f"{s:02d}|P|0|50|{X2}\n" for s in range(2, 6)) + E(6, 7, 8)
     + "08|FT|0|-|1\n=== page 2 ===\n01|HD|0|-|Go\n02|H2|0|-|Hm\n"
     + "".join(f"{s:02d}|P|0|50|{X2}\n" for s in range(3, 6)) + E(6, 7, 8) + "08|FT|0|-|2\n"),
    ("level-2 heading stays: two lines follow it",
     "@set width 600\n@set lines 8\n\n# Go\n\n" + " ".join(["xxxxx"] * 4) + "\n\n## Hm\n\n" + " ".join(["xxxxx"] * 8) + "\n",
     "=== page 1 ===\n01|H1|0|-|Go\n02|P|0|50|" + X2 + "\n03|P|0|50|" + X2 + "\n04|E|0|-|\n05|H2|0|-|Hm\n06|P|0|50|"
     + X2 + "\n07|P|0|50|" + X2 + "\n08|FT|0|-|1\n=== page 2 ===\n01|HD|0|-|Go\n02|P|0|50|" + X2 + "\n03|P|0|50|"
     + X2 + "\n" + E(4, 7, 8) + "08|FT|0|-|2\n"),
]


def hand_cases(S, fonts):
    bad = 0
    for name, src, want in HAND:
        _, ref = S.typeset(src, fonts)
        _, mine = typeset(src)
        ok = ref == want and mine == want
        bad += not ok
        print("ok " if ok else "BAD", "hand:", name)
        if not ok:
            for a, b in zip(want.splitlines(), ref.splitlines()):
                if a != b:
                    print("   want:", a)
                    print("   ref: ", b)
                    break
    return bad


def main():
    sys.path.insert(0, HERE)
    import solution as S
    fonts = S.load_fonts(os.path.join(HERE, "data", "fonts"))
    bad = hand_cases(S, fonts)
    for grp, ext in (("examples", ".gly"), ("inputs", ".gly")):
        base = os.path.join(HERE, "data", grp)
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(ext):
                continue
            src = open(os.path.join(base, fn)).read()
            n, mine = typeset(src)
            ans, ref = S.run_input(os.path.join(base, fn), fonts)
            probs = properties(ref, src)
            ok = mine == ref and not probs
            bad += not ok
            print("ok " if ok else "BAD", fn, ans, probs[:3])
            if mine != ref:
                for a, b in zip(mine.splitlines(), ref.splitlines()):
                    if a != b:
                        print("   check:", a)
                        print("   ref:  ", b)
                        break
    print("FAILURES:", bad)


main()
