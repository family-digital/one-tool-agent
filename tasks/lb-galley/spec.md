# GALLEY: a line-breaking and pagination engine

GALLEY sets a manuscript (`data/inputs/NAME.gly`) into pages using the font metrics in
`data/fonts/metrics.txt` and the hyphenation dictionary in `data/fonts/hyphens.txt`, and writes
a **listing** of every page, slot by slot (section 9). For each input you report the number of
pages and a hash of the listing (section 10).

All lengths are integers in **units**. All arithmetic in this document is integer arithmetic.

---------------------------------------------------------------------------------------

## 1. Settings

A manuscript may begin with setting lines `@set NAME VALUE` (VALUE a non-negative integer),
before its first block. Settings and their defaults:

| name | default | meaning |
|---|---|---|
| `width` | 3600 | the text width W |
| `lines` | 36 | slots per page L (header, body and footer) |
| `indent` | 150 | first-line indent of indented paragraphs |
| `space` | 65 | natural word space |
| `space-min` | 50 | the narrowest a word space may be |
| `space-max` | 105 | the widest a word space may be without trying to hyphenate |
| `list-indent` | 120 | indentation of list items |
| `code-width` | 45 | width of every character in a code block |
| `hyphen-before` | 2 | at least this many letters before a dictionary hyphenation point |
| `hyphen-after` | 3 | at least this many letters after it |

---------------------------------------------------------------------------------------

## 2. Fonts

### 2.1 metrics.txt

Lines starting with `%%` and blank lines are ignored. Other lines are either

    C WR WB WI

giving the widths of the character C in the three styles **R** (regular), **B** (bold) and **I**
(italic) — C is one printable ASCII character other than space, or the two characters `--`
for the em dash — or

    KERN S XY K

meaning: in style S (`R`, `B` or `I`), the character pair X followed by Y is kerned by K units
(K is usually negative). Every printable ASCII character from `!` to `~` has a width line.

### 2.2 hyphens.txt

One word per line, lowercase letters with `-` at its hyphenation points, e.g. `com-po-si-tion`.
The word is the letters without the hyphens (`composition`); a point after j letters lets the
word break after its j-th letter.

---------------------------------------------------------------------------------------

## 3. Manuscript structure

The manuscript is split into lines at `\n`. After the setting lines, it is a sequence of
**blocks** separated by one or more blank lines (a line holding only spaces is blank), with one
exception: a code block (3.4) runs from its opening fence to its closing fence even across
blank lines.

A block's kind is decided by its first line:

| first line | block |
|---|---|
| starts with `# ` | level-1 heading; its text is the rest of the block |
| starts with `## ` | level-2 heading |
| is exactly ```` ``` ```` | code block |
| starts with `- ` | list (see 3.3) |
| starts with `[^` followed by a label and `]: ` | footnote definition (see 3.5) |
| is exactly `@page` | page break |
| anything else | paragraph |

A block's **text** is its lines (without the marker of the first line: `# `, `## `, `- `,
`[^label]: `) joined with single spaces.

### 3.1 Flow blocks

The **flow** is the sequence of headings, paragraphs, list items, code blocks and page breaks, in
manuscript order. Footnote definitions are not part of the flow.

### 3.2 Paragraph indentation

A paragraph is **indented** (its first line starts `indent` units to the right) only when the
flow block just before it is also a paragraph.

### 3.3 Lists

In a list block, every line starting with `- ` starts a new **list item**; a line not starting
with `- ` continues the item above it. Each item is its own flow block.

### 3.4 Code blocks

A code block starts with a line ```` ``` ```` and ends at the next line that is exactly
```` ``` ````. The lines between are its **code lines**, taken verbatim except that trailing
spaces are removed (blank code lines are kept as empty code lines).

### 3.5 Footnotes

A footnote definition `[^label]: text` defines the footnote `label` (labels are letters and
digits). In flow text, `[^label]` is a **footnote reference**. Footnotes are numbered 1, 2, 3, ...
in the order of their first reference in the flow. Each label is referenced exactly once.

---------------------------------------------------------------------------------------

## 4. Inline text

The text of a heading, paragraph, list item or footnote is turned into **words**, each a list of
**glyphs**.

### 4.1 Reading the text

Scan the text left to right:

* `\` followed by `*`, `_`, `~`, `\` or `[` is that character as an ordinary character. `\-`
  is a **soft hyphen** glyph.
* `*` switches bold on or off; `_` switches italic on or off. (They are never nested or
  overlapped in the inputs; headings contain neither.) The style of an ordinary character is
  B while bold is on, I while italic is on, otherwise R. In a heading every character is B.
* `~` is a **no-break space** glyph.
* `--` is an **em dash** glyph (in the current style).
* `[^label]` is a **reference** glyph for that footnote.
* A space is a word separator. Runs of spaces count as one; spaces at the start and end are
  ignored.
* Any other character is an ordinary character glyph in the current style.

A **word** is a maximal run of glyphs between separators. A **letter** is A–Z or a–z.

### 4.2 Widths

* Ordinary character: its width in its style.
* Em dash: the `--` width in its style.
* No-break space: `space` (it never stretches or shrinks and is not a break point).
* Soft hyphen: 0.
* Reference to footnote n: the R widths of `[`, the digits of n, and `]`, added (no kerning).
* **Kerning**: for every two consecutive glyphs of a word that are both ordinary characters of
  the same style, if that style has a KERN for that pair, add K. (Any other glyph between two
  characters, a soft hyphen included, means they are not consecutive.)

The width of a word (or of a piece of a word) is the sum of its glyph widths and kerns.

### 4.3 Break points inside a word

A word may be broken at these points (a point lies between two glyphs):

1. **After a hyphen**: after an ordinary `-` that has a letter glyph somewhere before it and a
   letter glyph somewhere after it in the word. The `-` stays at the end of the line.
2. **After an em dash** that is not the last glyph of the word. The dash stays at the end of
   the line.
3. **At a soft hyphen**: the first piece ends just before the soft hyphen and gets an
   **added hyphen**; the second piece starts after it.
4. **Dictionary points**, only for a word that contains no `-`, em dash, soft hyphen or
   no-break space: remove the non-letter glyphs at the word's start and end; if what remains
   (the **core**) is all letters, starts with a lowercase letter, and its lowercase spelling is
   in hyphens.txt, then each of its hyphenation points after j letters with
   j >= `hyphen-before` and (length of the core − j) >= `hyphen-after` is a break point (between
   the core's j-th and (j+1)-th letter), and the first piece gets an **added hyphen**.

An **added hyphen** is an ordinary `-` glyph in the style of the glyph before it, appended to the
first piece, with its width but never kerned. A word broken at a point leaves the first piece
on the line and the second piece as the first word of the next line; the second piece may be
broken again later.

### 4.4 How a line is written

A line's text is its pieces joined with single spaces. Within a piece, glyphs are written as:
ordinary character -> itself; em dash -> `--`; no-break space -> `~`; reference -> `[n]`;
soft hyphen -> nothing; added hyphen -> `-`.

---------------------------------------------------------------------------------------

## 5. Breaking text into lines

### 5.1 Paragraphs, list items, footnotes

Each such block is broken into lines independently of where it lands on a page. Every line has
an **available width** A and a left offset x:

| block | first line | other lines |
|---|---|---|
| indented paragraph | A = W − indent, x = indent | A = W, x = 0 |
| other paragraph | A = W, x = 0 | A = W, x = 0 |
| list item | A = W − list-indent, x = list-indent | the same |
| footnote | A = W, x = 0 | A = W, x = 0 |

The words of a footnote are the word `n.` (n = its number, style R) followed by the words of its
text.

Lines are built one at a time. The **next piece** is the second piece left over from a broken
word, if any, else the next word.

1. Start the line with the next piece P. If width(P) > A, P is **hyphenated to fit**: among its
   break points (4.3; for a second piece, the word's break points that lie inside it) take the
   **last** one (furthest into the word) whose first piece, with its
   added hyphen if any, has width <= A. If there is one, the line is that first piece alone and
   the line is finished (go to 4). If there is none, the line is P alone and it is **overfull**;
   the line is finished (go to 4).
2. Add words: while there is a next word N with `width so far` + `space-min` + width(N) <= A,
   add N to the line. Here `width so far` is the sum of the widths of the pieces already on the
   line plus `space-min` for each gap between them. Below, w is the sum of the widths of the
   pieces on the line and g the number of gaps (pieces − 1).
3. If there is no next word, finish the line. Otherwise the next word N does not fit:
   * if g >= 1 and A − w <= g × `space-max`, finish the line here;
   * otherwise try to hyphenate N: take the last break point of N whose first piece (with its
     added hyphen if any) fits, that is `width so far` + `space-min` + width(first piece) <= A.
     If there is one, add that first piece to the line (the second piece becomes the next
     piece) and finish the line. If there is none, finish the line as it is.
4. A finished line after which no piece remains is the block's **last line** and is
   **natural**; every other line is **justified**.

### 5.2 Gaps

Let w be the sum of the line's piece widths and g its number of gaps.

* **Justified**, g >= 1: the total T = A − w is shared out: every gap gets T div g, and the
  first (T mod g) gaps, from the left, get one unit more. (T can exceed g × `space-max`; that
  is a loose line, written as usual.)
* **Natural**: every gap is `space`, provided w + g × `space` <= A; otherwise the line is
  justified as above.
* A line with g = 0 has no gaps.

### 5.3 Headings

A heading's words (all style B) are broken greedily with natural spaces and no hyphenation:
each line starts with the next word, and the next word is added while
`width so far` + `space` + width(N) <= A (here `width so far` counts gaps as `space`), with
A = W and x = 0. A word wider than W alone on its line is overfull. Every gap is `space`.

### 5.4 Code lines

Each code line of c characters is cut into chunks of at most m = W div `code-width` characters
(the first m, the next m, ...); an empty code line is one empty chunk. Each chunk is one line,
x = 0, no gaps, its text the chunk verbatim.

---------------------------------------------------------------------------------------

## 6. Pages

A page has slots 1 to L. On page 1, the **body** is slots 1 to L−1. On every later page, slot
1 is the **header** and the body is slots 2 to L−1. Slot L is always the **footer**.

The body is filled from the top. **Footnotes** placed on a page fill the bottom of its body:
if a page has any footnotes, the lowest F body slots hold a **separator** slot followed by the
footnote lines, in the order the footnotes were placed; F = 1 + their total number of lines.
Body slots between the last flow line and the footnote area are **empty**.

A page **has content** if a flow line (or an empty slot from 7.3) has been placed on it.

---------------------------------------------------------------------------------------

## 7. Placing the flow

Blocks are placed in flow order on the **current page**, starting with page 1. The **cursor**
is the next free body slot. "Start a new page" means: the current page is finished and the
next page becomes current, with the cursor at its first body slot and no footnotes.

### 7.1 How many lines fit

Placing a line with footnote references also places, on the same page, every footnote it
references (in the order of the references in the line). For a list of lines, **fit** is the
largest number k such that the first k lines, together with all the footnotes they reference,
fit in the current page: that is, (cursor position + k − 1) + F' <= L − 1, where F' is the
footnote area the page would then have (1 + all footnote lines on the page, counting the
footnotes already there; 0 if there are none).

### 7.2 Paragraphs and list items

Let the block have n lines and let i be the number of its lines already placed (0 at first).
The remaining lines are lines i+1 to n.

1. Let f = the fit of the remaining lines. If f = n − i, place them all; the block is done.
2. Otherwise choose the largest k with 1 <= k <= f such that
   * k >= 2, or i > 0 (the first line of a block is never left alone at the bottom of a page),
     and
   * n − i − k >= 2 (the last line of a block is never alone at the top of a page).
   If such a k exists, place k lines, add k to i, start a new page, and go back to 1.
3. If there is no such k: if the current page has content, start a new page and go back to 1.
   If it has no content, place f lines anyway (add f to i), start a new page, and go back to 1.
   (In the inputs, f is never 0 on a page without content.)

### 7.3 Headings

* **Level 1**: if the current page has content, start a new page. Place the heading's lines.
* **Level 2**: if the current page has no content, place the heading's lines. Otherwise
  tentatively place one **empty slot** (the slot just takes the cursor down one) and then the
  heading's lines. The heading **moves** if
  * its lines do not all fit (7.1) below the empty slot, or
  * **keep with next**: the flow block after it is a paragraph, list item or code block, and
    the number of lines that block would place on this page by its own rule (7.2 with i = 0, or
    7.4), with the heading tentatively placed, is 0.

  A heading that moves: undo the tentative placement, start a new page, and place the heading's
  lines there, without an empty slot.

### 7.4 Code blocks

Code lines are placed one at a time; when the next one does not fit (fit = 0), start a new
page. (No other rule applies to code.)

### 7.5 Page breaks

`@page`: if the current page has content, start a new page.

### 7.6 The end

After the last block, the current page is finished. Every page that was started is part of the
output, even one left without content.

---------------------------------------------------------------------------------------

## 8. Header and footer

* The header of page p (p >= 2) is the text of the most recent level-1 heading placed on page p
  or an earlier page (its words joined by single spaces, as written per 4.4), or empty if there
  is none.
* The footer of page p is p in decimal.

---------------------------------------------------------------------------------------

## 9. The listing

For each page in order: a line `=== page P ===`, then one line for each slot 1 to L:

    SS|KIND|X|GAPS|TEXT

* `SS`: the slot number with two digits (`01`, `02`, ... ; three if L >= 100).
* `KIND`, X, GAPS, TEXT by what the slot holds:

| slot holds | KIND | X | GAPS | TEXT |
|---|---|---|---|---|
| header | `HD` | 0 | `-` | the header |
| footer | `FT` | 0 | `-` | the page number |
| empty body slot | `E` | 0 | `-` | (empty) |
| footnote separator | `S` | 0 | `-` | (empty) |
| paragraph line | `P` | x | gaps | the line (4.4) |
| first line of a list item | `I1` | x | gaps | the line |
| other list item line | `I` | x | gaps | the line |
| footnote line | `N` | x | gaps | the line |
| level-1 / level-2 heading line | `H1` / `H2` | 0 | gaps | the line |
| code line | `C` | 0 | `-` | the chunk |

GAPS is the line's gap widths in order, comma-separated (e.g. `66,66,65`), or `-` when the
line has no gaps. An overfull line has `!` appended to its KIND (e.g. `P!`). Every line of the
listing ends with `\n`.

---------------------------------------------------------------------------------------

## 10. The answer

For each input: `PAGES:HASH`, where PAGES is the number of pages and HASH is the first 16
lowercase hex digits of the SHA-256 of the listing (UTF-8, every line ending in `\n`).

---------------------------------------------------------------------------------------

## 11. The examples folder

`data/examples/` holds worked manuscripts `E.gly` with their full listings `E.listing` and
answers `E.answer`. They use the same fonts and dictionary.

---------------------------------------------------------------------------------------

## 12. Two worked cases

These use the shipped metrics. Widths: `x` = 55 R, so `xxxxx` = 275; `[` = 36, `1` = 58,
`]` = 39; `.` = 28; KERN R `1.` = −2, KERN R `To` = −9, KERN R `ty` = −1. The dictionary has
`ty-pog-raphy`.

### 12.1 A hyphenated, justified line

    @set width 700
    @set lines 8

    Today typography to.

* `Today` = 69+56+61+59+60 − 9 (`To`) = 296. `typography` = 539 − 1 (`ty`) = 538.
  `to.` = 29+56+28 = 113.
* Line 1 (A = 700): `Today`; then 296 + 50 + 538 > 700, so `typography` does not fit. g = 0,
  so hyphenation is tried. Its points are after 2 and 5 letters (both allowed by
  `hyphen-before` 2 and `hyphen-after` 3). `typog-` = 261 + 38 (the added hyphen) = 299, and
  296 + 50 + 299 = 645 <= 700: the line is `Today typog-`. It is justified: T = 700 − 595 =
  105, one gap.
* Line 2: `raphy` (277) then `to.`: 277 + 50 + 113 <= 700. No word remains: the last line is
  natural, 390 + 65 <= 700, gap 65.

```
=== page 1 ===
01|P|0|105|Today typog-
02|P|0|65|raphy to.
03|E|0|-|
04|E|0|-|
05|E|0|-|
06|E|0|-|
07|E|0|-|
08|FT|0|-|1
```

### 12.2 A footnote that moves its line

    @set width 600
    @set lines 8
    @set indent 0

    xxxxx xxxxx xxxxx xxxxx

    xxxxx xxxxx xxxxx xxxxx xxxxx x[^a] xxxxx xxxxx xxxxx xxxxx

    [^a]: xxxxx xxxxx xxxxx

* Every line of two `xxxxx` is 600 − 550 = 50 per gap. A last line of two is natural only if
  550 + 65 <= 600, which fails, so it is justified too (gap 50).
* The second paragraph is indented (a paragraph comes before it), with indent 0. Its lines:
  `xxxxx xxxxx`, `xxxxx xxxxx`, `xxxxx x[1]` (275 + 50 + 55 + 133 = 513; the next word does not
  fit; A − w = 137 > 1 × 105, so hyphenation is tried, but `xxxxx` has no break points: gap 137),
  `xxxxx xxxxx`, `xxxxx xxxxx`. n = 5.
* The footnote's words are `1.` (58 + 28 − 2 = 84) and three `xxxxx`: lines `1. xxxxx` (gap
  600 − 359 = 241) and `xxxxx xxxxx` (gap 50). Its area is F = 1 + 2 = 3.
* The first paragraph takes slots 1–2; the cursor is 3. Fit of the second paragraph: its first
  two lines go in slots 3 and 4 (no footnotes yet); its third would go in slot 5 with F' = 3,
  and 5 + 3 > 7. So f = 2, and k = 2 is allowed (3 lines remain), so 2 lines are placed and a
  new page starts. On page 2 the body is slots 2–7; the three remaining lines fit (slot 4 + 3
  <= 7) and the footnote fills slots 5–7.

```
=== page 1 ===
01|P|0|50|xxxxx xxxxx
02|P|0|50|xxxxx xxxxx
03|P|0|50|xxxxx xxxxx
04|P|0|50|xxxxx xxxxx
05|E|0|-|
06|E|0|-|
07|E|0|-|
08|FT|0|-|1
=== page 2 ===
01|HD|0|-|
02|P|0|137|xxxxx x[1]
03|P|0|50|xxxxx xxxxx
04|P|0|50|xxxxx xxxxx
05|S|0|-|
06|N|0|241|1. xxxxx
07|N|0|50|xxxxx xxxxx
08|FT|0|-|2
```
