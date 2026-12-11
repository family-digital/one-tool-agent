"""Writes data/ for lb-galley from scratch: SPEC.md, fonts/, examples/, inputs/.

Deterministic: all text comes from random.Random with fixed seeds.
Example listings come from solution.py, which is checked independently (check_ref.py).
"""
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

# ------------------------------------------------------------------ fonts

BASE = {  # rough regular widths by character, before noise
    **{c: 230 for c in "abcdeghknopqsuvxyz"}, **{c: 120 for c in "ijlt"}, "f": 150, "r": 160, "m": 350,
    "w": 330, **{c: 320 for c in "ABCDEGHKNOPQRUVXYZ"}, **{c: 160 for c in "IJ"}, "F": 280, "L": 270,
    "M": 400, "S": 260, "T": 280, "W": 420, **{c: 230 for c in "0123456789"},
    ".": 115, ",": 115, ";": 125, ":": 125, "!": 150, "?": 200, "'": 90, '"': 180, "(": 150, ")": 150,
    "[": 150, "]": 150, "{": 210, "}": 210, "-": 150, "_": 230, "/": 130, "\\": 130, "*": 230, "&": 350,
    "%": 380, "$": 230, "#": 230, "@": 420, "+": 260, "=": 260, "<": 260, ">": 260, "|": 110, "~": 260,
    "^": 210, "`": 150,
}
KERNS = {
    "R": {"AV": -38, "AW": -30, "AY": -35, "AT": -30, "LT": -40, "LV": -36, "LY": -34, "PA": -28, "TA": -30,
          "Ta": -36, "Te": -34, "To": -36, "Tr": -20, "Ty": -22, "Va": -30, "Ve": -28, "Vo": -30, "Wa": -24,
          "We": -22, "Wo": -22, "Ya": -34, "Yo": -36, "av": -10, "ff": -8, "fo": -6, "r.": -22, "r,": -22,
          "y.": -26, "y,": -26, "v.": -24, "w.": -20, "f.": -12, "ke": -6, "ty": -5, "ve": -5, "1.": -10,
          "ro": -4, "ow": -7},
    "B": {"AV": -42, "To": -40, "Ta": -40, "Te": -38, "Va": -34, "Wa": -28, "Yo": -40, "r.": -24, "y.": -28,
          "ff": -10, "ty": -6, "ve": -6},
    "I": {"AV": -30, "To": -30, "Te": -28, "Va": -26, "f.": -18, "ff": -14, "fo": -10, "r.": -18, "y.": -20,
          "ve": -8, "ow": -6},
}


def make_metrics():
    r = random.Random(4242)
    lines = ["%% GALLEY metrics: character, width in R, B and I styles; then kerning pairs",
             "%% the em dash is written --"]
    for code in range(33, 127):
        c = chr(code)
        b = BASE[c] / 4
        wr = round(b) + r.randint(-3, 3)
        wb = round(b * 1.09) + r.randint(-2, 3)
        wi = round(b * 0.96) + r.randint(-3, 2)
        lines.append(f"{c} {wr} {wb} {wi}")
    lines.append("-- 118 125 114")
    for st in "RBI":
        for pair, k in KERNS[st].items():
            lines.append(f"KERN {st} {pair} {round(k / 4)}")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ vocabulary

SHORT = ("the of and a to in is it that was for on as with by at from or an be this which are not but had "
         "his her they you were all one their there been has have more when will would who so if no out "
         "up into than them can only other new some could time these two may then do first any my now such "
         "like our over man me even most made after also did many before must through back years where much "
         "your way well down should because each just those people how too little state good very make world "
         "still own see men work long get here between both life being under never day same another know "
         "while last might us great old year off come since against go came right used take three").split()
MEDIUM = ("paper letter column margin border press proof ink plate metal sheet folio quire signature binding "
          "reader writer editor printer chapter section figure table index title author volume edition "
          "measure leading kerning spacing ligature serif glyph cursive roman italic weight stroke "
          "balance rhythm texture contrast colour pattern harvest orchard window lantern harbour island "
          "meadow river valley summit garden market village kitchen bridge tower").split()
LONG = ("typography composition justification hyphenation pagination manuscript proofreader compositor "
        "illuminated parchment calligraphy alphabetical typesetting particularly extraordinary considerable "
        "unfortunately independently correspondence interpretation administration communication "
        "consideration understanding development government information international organization "
        "relationship responsibility significantly traditionally remarkable accomplished paragraphs "
        "punctuation abbreviation characteristic distinguished experimental imagination illustration "
        "manufacturer mathematical measurements nevertheless observations particularly performances "
        "photographic preparation professional representation satisfactory substantially temperature "
        "therefore throughout unnecessary vocabulary workmanship encyclopaedia bibliography "
        "lithographic typefounder letterpress readability legibility proportional monospaced "
        "contemporaries apprenticeship craftsmanship ornamentation reproduction "
        "complementary disproportionate electrotype inexhaustible intermediate mechanical").split()
NODICT = ("strengths rhythmically twelfthly knightsbridge schadenfreude witchcraft "
          "postmarked breakthroughs latchstring").split()
CAPS = ("Gutenberg Garamond Baskerville Caslon Bodoni Jenson Manutius Plantin Elzevir Fournier Didot "
        "Bembo Granjon Janson Bulmer Antwerp Amsterdam Mainz Venice Strasbourg Lyon Basel Frankfurt "
        "Typographical Encyclopaedia International Administration").split()


def syllabify(word):
    """A deterministic split heuristic used to write the dictionary (the dictionary is just data)."""
    v = set("aeiouy")
    digraphs = {"sh", "ph", "th", "ch", "ck", "gh", "wh", "qu"}
    pts = []
    i = 1
    while i < len(word) - 1:
        a, b = word[i - 1], word[i]
        if a in v and b not in v and i + 1 < len(word) and word[i + 1] in v:
            pts.append(i)            # V-CV
        elif (a not in v and b not in v and i >= 2 and word[i - 2] in v and i + 1 < len(word)
              and word[i + 1] in v and word[i - 1:i + 1] not in digraphs):
            pts.append(i)            # VC-CV
        i += 1
    pts = [p for p in pts if p >= 2 and len(word) - p >= 3]
    out = []
    last = 0
    for p in pts:
        out.append(word[last:p])
        last = p
    out.append(word[last:])
    return "-".join(out)


def make_hyphens():
    words = sorted(set(LONG + [w for w in MEDIUM if len(w) >= 7]
                       + ["typographical", "encyclopaedia", "international", "administration"]))
    return "\n".join(syllabify(w) for w in words) + "\n"


# ------------------------------------------------------------------ prose

class Prose:
    def __init__(self, seed, long_rate=0.12, caps_rate=0.04, style_rate=0.0, kern_rate=0.0, mark_rate=0.0,
                 nodict_rate=0.0):
        self.r = random.Random(seed)
        self.long_rate = long_rate
        self.caps_rate = caps_rate
        self.style_rate = style_rate
        self.kern_rate = kern_rate
        self.mark_rate = mark_rate
        self.nodict_rate = nodict_rate

    def word(self):
        r = self.r
        x = r.random()
        if x < self.long_rate:
            return r.choice(LONG)
        if x < self.long_rate + self.nodict_rate:
            return r.choice(NODICT)
        if x < self.long_rate + self.nodict_rate + self.caps_rate:
            return r.choice(CAPS)
        if x < 0.45:
            return r.choice(MEDIUM)
        return r.choice(SHORT)

    def sentence(self):
        r = self.r
        n = r.randint(6, 18)
        words = [self.word() for _ in range(n)]
        words[0] = words[0][0].upper() + words[0][1:]
        if self.kern_rate and r.random() < self.kern_rate:
            words.insert(r.randint(0, len(words)), r.choice(["AVANT", "Tower", "Yonder", "Vast", "WAVY", "Tea",
                                                            "LATTE", "Today", "Very", "Wavy", "Ye", "AT"]))
        if self.style_rate and r.random() < self.style_rate:
            j = r.randint(0, len(words) - 1)
            k = min(len(words), j + r.randint(1, 3))
            mark = r.choice("*_")
            words[j] = mark + words[j]
            words[k - 1] = words[k - 1] + mark
        if self.mark_rate and r.random() < self.mark_rate:
            j = r.randint(1, len(words) - 1)
            kind = r.choice(["dash", "spaced-dash", "nbsp", "hyphen", "soft", "paren", "quote"])
            if kind == "dash":
                words[j - 1] = words[j - 1] + "--" + words[j]
                del words[j]
            elif kind == "spaced-dash":
                words.insert(j, "--")
            elif kind == "nbsp":
                words[j - 1] = words[j - 1] + "~" + words[j]
                del words[j]
            elif kind == "hyphen":
                words[j - 1] = words[j - 1] + "-" + words[j]
                del words[j]
            elif kind == "soft":
                w = words[j]
                if len(w) > 5:
                    c = r.randint(2, len(w) - 3)
                    words[j] = w[:c] + "\\-" + w[c:]
            elif kind == "paren":
                words[j] = "(" + words[j] + ")"
            elif kind == "quote":
                words[j] = '"' + words[j] + '",'
        for j in range(1, len(words) - 1):
            if r.random() < 0.07:
                words[j] += r.choice([",", ",", ";", ":"])
        return " ".join(words) + r.choice([".", ".", ".", "?", "!"])

    def paragraph(self, sentences):
        return " ".join(self.sentence() for _ in range(sentences))

    def wrap(self, text, width=78):
        """Manuscript line wrapping (the manuscript's own line breaks mean nothing)."""
        out = []
        cur = ""
        for w in text.split(" "):
            if cur and len(cur) + 1 + len(w) > width:
                out.append(cur)
                cur = w
            else:
                cur = (cur + " " + w) if cur else w
        if cur:
            out.append(cur)
        return "\n".join(out)


def doc(settings, blocks):
    head = "".join(f"@set {k} {v}\n" for k, v in settings)
    return head + ("\n" if head else "") + "\n\n".join(blocks) + "\n"


def build_examples():
    ex = {}
    p = Prose(7, long_rate=0.10)
    ex["e1_paragraphs"] = doc([], [p.wrap(p.paragraph(4)), p.wrap(p.paragraph(3)), p.wrap(p.paragraph(5))])
    p = Prose(8, long_rate=0.08, style_rate=0.3)
    ex["e2_structure"] = doc([("lines", 30)], [
        "# On the Composing Room",
        p.wrap(p.paragraph(4)), p.wrap(p.paragraph(3)),
        "## Cases and sorts",
        p.wrap(p.paragraph(5)),
        "- " + p.wrap(p.paragraph(1)) + "\n- " + p.wrap(p.paragraph(2)) + "\n- " + p.wrap(p.paragraph(1)),
        "```\nlockup(forme, chase):\n    quoins = tighten(chase, turns=3)\n\n    return proof(forme)\n```",
        p.wrap(p.paragraph(6)),
        "## Proofs",
        p.wrap(p.paragraph(7)), p.wrap(p.paragraph(2)),
    ])
    p = Prose(9, long_rate=0.18, mark_rate=0.3)
    ex["e3_notes"] = doc([("width", 3000), ("lines", 28)], [
        p.wrap(p.paragraph(4) + " The forme[^a] was locked."),
        p.wrap(p.paragraph(5)),
        p.wrap("Some printers kept a register[^b] of every job. " + p.paragraph(4)),
        "[^a]: A forme is type and blocks locked in a chase.",
        "[^b]: " + p.wrap(p.paragraph(2)),
        p.wrap(p.paragraph(6)),
    ])
    return ex


def build_inputs():
    ins = {}
    # g01: plain paragraphs, defaults
    p = Prose(101, long_rate=0.05)
    ins["g01_plain"] = doc([], [p.wrap(p.paragraph(n)) for n in (3, 4, 2, 5)])
    # g02: styles and kerning
    p = Prose(102, long_rate=0.06, style_rate=0.6, kern_rate=0.7, caps_rate=0.08)
    blocks = [p.wrap(p.paragraph(n)) for n in (4, 5, 3, 6, 4)]
    blocks.insert(2, p.wrap("*AVANT* garde _Tower_ of *Ta*ble and _To_day; bold*face* and ital_ic_ mid-word "
                            "styles, *Very* _WAVY_ text. " + p.paragraph(2)))
    ins["g02_styles"] = doc([], blocks)
    # g03: hyphenation in a narrow measure
    p = Prose(155, long_rate=0.35, caps_rate=0.1, mark_rate=0.25)
    ins["g03_hyphens"] = doc([("width", 2400), ("hyphen-before", 3), ("hyphen-after", 3)],
                             [p.wrap(p.paragraph(n)) for n in (5, 4, 6, 3, 5)] +
                             [p.wrap("Extra\\-ordinary state-of-the-art type\\-founders and Typographical "
                                     "Encyclopaedia volumes: (typography), \"justification\", "
                                     "hyphenation; " + p.paragraph(3))])
    # g04: widows and orphans over several short pages
    p = Prose(111, long_rate=0.1)
    sizes = [p.r.choice([1, 2, 2, 3, 3, 4, 5, 6]) for _ in range(18)]
    ins["g04_widows"] = doc([("lines", 20)], [p.wrap(p.paragraph(n)) for n in sizes])
    # g05: chapters, headers, keep-with-next, page breaks
    p = Prose(105, long_rate=0.1, style_rate=0.2)
    b = ["# The Workshop", p.wrap(p.paragraph(4)), p.wrap(p.paragraph(5)), "## Frames and cases",
         p.wrap(p.paragraph(3)), p.wrap(p.paragraph(6)), "## The imposing stone", p.wrap(p.paragraph(5)),
         p.wrap(p.paragraph(4)), "## Chases", p.wrap(p.paragraph(2)), "@page", p.wrap(p.paragraph(3)),
         "# The Pressroom", "## Platens", p.wrap(p.paragraph(5)), p.wrap(p.paragraph(4)),
         "## Cylinders and the long arm of the flatbed press in a busy shop", p.wrap(p.paragraph(3)),
         p.wrap(p.paragraph(7)), "## Ink", p.wrap(p.paragraph(2)), "# Afterword", p.wrap(p.paragraph(3)),
         "@page"]
    ins["g05_chapters"] = doc([("lines", 20)], b)
    # g06: footnotes
    p = Prose(106, long_rate=0.12)
    b = []
    notes = []
    for k in range(9):
        text = p.paragraph(p.r.randint(2, 6))
        words = text.split(" ")
        pos = p.r.randint(3, len(words) - 2)
        words[pos] = words[pos] + f"[^n{k}]"
        if k % 3 == 1:
            pos2 = p.r.randint(pos + 1, len(words) - 1)
            words[pos2] = words[pos2] + f"[^m{k}]"
            notes.append(f"[^m{k}]: " + p.wrap(p.paragraph(1)))
        b.append(p.wrap(" ".join(words)))
        notes.append(f"[^n{k}]: " + p.wrap(p.paragraph(p.r.choice([1, 1, 2, 3]))))
    ins["g06_footnotes"] = doc([("lines", 30)], b[:4] + notes[:5] + b[4:] + notes[5:])
    # g07: lists and code
    p = Prose(107, long_rate=0.1)
    code1 = ("```\ndef impose(pages, sheet):\n    # place pages on a sheet for folding into a signature\n"
             "    order = [8, 1, 4, 5, 6, 3, 2, 7]   \n\n    return [pages[i - 1] for i in order if i <= len(pages)]"
             "  # trailing comment that runs on well past the measure of the column\n```")
    code2 = "```\n" + "\n".join(f"row {i:02d}: " + " ".join(p.word() for _ in range(p.r.randint(2, 9)))
                               for i in range(1, 19)) + "\n```"
    items = "\n".join("- " + p.wrap(p.paragraph(p.r.choice([1, 1, 2, 3]))) for _ in range(6))
    b = [p.wrap(p.paragraph(3)), items, code1, p.wrap(p.paragraph(4)), p.wrap(p.paragraph(2)), code2,
         "- " + p.wrap(p.paragraph(2)) + "\n- " + p.wrap(p.paragraph(1)), p.wrap(p.paragraph(5))]
    ins["g07_lists_code"] = doc([("lines", 26), ("list-indent", 150)], b)
    # g08: tight settings, loose and overfull lines
    p = Prose(108, long_rate=0.2, nodict_rate=0.08, caps_rate=0.08)
    b = [p.wrap(p.paragraph(n)) for n in (4, 3, 5)]
    b.insert(1, p.wrap("Consider http://www.example-press.test/catalogue/typefounders/specimens and "
                       "Knightsbridge or rhythmically schadenfreude witchcraft. " + p.paragraph(2)))
    ins["g08_tight"] = doc([("width", 2000), ("space-min", 56), ("space-max", 74), ("space", 62),
                            ("indent", 100), ("lines", 40)], b)
    # g09: marks: em dashes, no-break spaces, escapes, punctuation around hyphenation
    p = Prose(142, long_rate=0.2, mark_rate=0.9)
    b = [p.wrap(p.paragraph(n)) for n in (5, 4, 6)]
    b.insert(1, p.wrap("Escapes: \\*not bold\\*, \\_not italic\\_, a tilde \\~ and a backslash \\\\; "
                       "Mr.~J.~Smith paid 12~shillings--a considerable sum--for the "
                       "(typography)[^z] and \"composition,\" -- then left. " + p.paragraph(2)))
    b.append("[^z]: Typography -- the craft -- is " + p.paragraph(1))
    ins["g09_marks"] = doc([("width", 2400)], b)
    # g10: a small book
    p = Prose(110, long_rate=0.14, style_rate=0.15, mark_rate=0.15, caps_rate=0.05, kern_rate=0.1)
    b = []
    notes = []
    fn = 0
    for ch in range(4):
        b.append("# " + ["Origins", "The Craft of the Compositor", "Machines", "Endings"][ch])
        for sec in range(p.r.randint(1, 3)):
            if sec or p.r.random() < 0.5:
                b.append("## " + " ".join(p.word() for _ in range(p.r.randint(2, 5))).capitalize())
            for _ in range(p.r.randint(2, 5)):
                text = p.paragraph(p.r.randint(1, 7))
                if p.r.random() < 0.3:
                    words = text.split(" ")
                    pos = p.r.randint(1, len(words) - 1)
                    words[pos] += f"[^f{fn}]"
                    notes.append(f"[^f{fn}]: " + p.wrap(p.paragraph(p.r.choice([1, 1, 2]))))
                    fn += 1
                    text = " ".join(words)
                b.append(p.wrap(text))
            if p.r.random() < 0.4:
                b.append("\n".join("- " + p.wrap(p.paragraph(p.r.choice([1, 2]))) for _ in range(p.r.randint(2, 4))))
            if p.r.random() < 0.25:
                b.append("```\n" + "\n".join(" ".join(p.word() for _ in range(p.r.randint(1, 12)))
                                             for _ in range(p.r.randint(2, 6))) + "\n```")
    ins["g10_book"] = doc([("lines", 34), ("width", 3400)], b + notes)
    return ins


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    data = os.path.join(HERE, "data")
    if os.path.exists(data):
        shutil.rmtree(data)
    for sub in ("fonts", "examples", "inputs"):
        os.makedirs(os.path.join(data, sub))
    with open(os.path.join(HERE, "spec.md"), encoding="utf-8") as f:
        write(os.path.join(data, "SPEC.md"), f.read())
    write(os.path.join(data, "fonts", "metrics.txt"), make_metrics())
    write(os.path.join(data, "fonts", "hyphens.txt"), make_hyphens())
    fonts = S.load_fonts(os.path.join(data, "fonts"))
    for name, text in build_examples().items():
        path = os.path.join(data, "examples", name + ".gly")
        write(path, text)
        ans, listing = S.run_input(path, fonts)
        write(os.path.join(data, "examples", name + ".listing"), listing)
        write(os.path.join(data, "examples", name + ".answer"), ans + "\n")
    for name, text in build_inputs().items():
        write(os.path.join(data, "inputs", name + ".gly"), text)


if __name__ == "__main__":
    main()
