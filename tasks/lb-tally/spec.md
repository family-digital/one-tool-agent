# TALLY: a pipeline query language over typed tables

TALLY queries read the tables in `data/tables/` and produce one result table each. This
document defines the table files, the language, its values and their exact arithmetic, every
stage and function, the output text, and the **answer** you report for each query. There is no
other documentation; where something is not stated as allowed, it does not occur in the
queries you are given.

---------------------------------------------------------------------------------------

## 1. Tables

Each file `data/tables/NAME.csv` is the table `NAME`. Files are UTF-8 (in practice ASCII),
lines end with `\n`, the last line also ends with `\n`.

The first line is the header: comma-separated `column:type` pairs, e.g.
`id:int,name:text,joined:date`. Types are `int`, `dec`, `text`, `date`, `bool`.

Every other line is one row, with exactly one field per column, separated by commas:

* A field is either **unquoted** (any characters except `,` and `"`) or **quoted**:
  `"` ... `"`, where `""` inside stands for one `"`. Quoted fields may contain commas and
  leading or trailing spaces, which are kept.
* An empty unquoted field is **null** in every column type.
* A quoted empty field (`""`) is the empty text in a `text` column, and null in any other.
* `int`: an optional `-` and digits. `dec`: an optional `-`, digits, and optionally `.` and
  more digits; the number of digits after the point is the value's **scale** (`12` has scale 0,
  `12.5` scale 1, `12.50` scale 2). `date`: `YYYY-MM-DD`. `bool`: `true` or `false`. `text`:
  the field's characters, unchanged (no trimming).

Row order in the file is the table's row order. Row order matters (section 6).

---------------------------------------------------------------------------------------

## 2. Values

A value is **null** or has one of five types:

| type | values | written in output as |
|---|---|---|
| int | any integer (no size limit) | decimal digits, `-` if negative: `-42` |
| dec | an exact decimal number **with a scale** s (0 to any): the pair (unscaled integer n, s) meaning n / 10^s | see 2.1 |
| text | a string of characters | the characters, unchanged |
| date | a calendar date (proleptic Gregorian) | `YYYY-MM-DD` |
| bool | true, false | `true`, `false` |

Null is written `NULL` in output.

### 2.1 Decimals

A dec keeps its scale: `1.5` and `1.50` are equal in value but `1.50` has scale 2 and is
written `1.50`. A dec is written as: a `-` if the value is negative (a zero value is never
written with `-`), the integer part in decimal (at least one digit), then, if the scale is
above 0, a `.` and exactly `scale` fractional digits. Examples: (n=-5, s=2) is `-0.05`;
(n=0, s=3) is `0.000`; (n=1234, s=0) is `1234`.

**Rounding modes.** "Round to scale t, half even" means: take the exact value, keep t
fractional digits, and if the discarded part is exactly half a unit in the last kept place,
round to the neighbour whose last kept digit is even; otherwise round to the nearer neighbour.
"Half away" is the same except that an exact half rounds away from zero. Example: 2.525 to
scale 2 is 2.52 half even and 2.53 half away; -2.525 is -2.52 and -2.53. Raising the scale
(t above the value's scale) just appends zeros.

### 2.2 Numbers together

int and dec are both **numbers**. Where a dec is needed, an int x is treated as the dec
(x, scale 0).

---------------------------------------------------------------------------------------

## 3. Query files

A query file `NAME.tq` holds:

    let NAME1 = PIPELINE ;
    let NAME2 = PIPELINE ;
    ...
    PIPELINE [;]

zero or more `let` definitions, each ending with `;`, then exactly one final pipeline
(optionally followed by `;`). The final pipeline's result is the query's result.

A **pipeline** is `from SOURCE` followed by zero or more stages, each introduced by `|`:

    from orders | where qty > 2 | sort -qty

Whitespace, including newlines, is insignificant between tokens. `#` starts a comment that
runs to the end of the line (not inside a string literal).

### 3.1 Tokens

* **Names**: `[A-Za-z_][A-Za-z0-9_]*`, case-sensitive. Names are used for tables, lets, columns,
  functions and join aliases.
* **Keywords** (lowercase only; a keyword cannot be used as a name): `from where derive select
  drop rename join on kind group agg sort take offset distinct window partition order compute
  append let as and or not is null true false in between`.
* **Literals**:
  * int: digits, e.g. `42` (there are no negative literals: `-3` is unary minus applied to 3);
  * dec: digits `.` digits, e.g. `0.10` (scale = number of digits after the point, here 2);
  * text: `"..."` with escapes `\"`, `\\`, `\n`, `\t` (no other escapes, no raw newline);
  * date: `@YYYY-MM-DD`, e.g. `@2024-03-01` (must be a valid date);
  * `true`, `false`, `null`.
* **Symbols**: `== != < <= > >= ++ + - * / // % ( ) , = | . ;`

Anything that cannot be tokenized or parsed by the grammar is a **SYNTAX** error.

### 3.2 Sources and lets

`from SOURCE` and the `join` and `append` stages name a source: a `let` or a table. A pipeline
inside `let X = ...` may only refer to lets defined **before** X (and to tables). The final
pipeline may refer to all lets. A name that is neither a visible let nor a table is a NAME
error. Defining the same let name twice, or a let with the same name as a table, is a NAME
error (raised before anything is evaluated).

**Lets are lazy.** A let is evaluated only when a pipeline that is being evaluated refers to it,
and then once (its result is reused). A let that is never referred to is never evaluated, so
errors inside it never happen (but a SYNTAX error anywhere in the file is always an error: the
whole file is parsed first).

---------------------------------------------------------------------------------------

## 4. Expressions

### 4.1 Grammar and precedence

From lowest to highest precedence:

    expr     := or
    or       := and { "or" and }
    and      := not { "and" not }
    not      := "not" not | cmp
    cmp      := concat [ CMPOP concat
                       | "is" ["not"] "null"
                       | ["not"] "in" "(" expr { "," expr } ")"
                       | ["not"] "between" concat "and" concat ]
    concat   := add { "++" add }
    add      := mul { ("+" | "-") mul }
    mul      := unary { ("*" | "/" | "//" | "%") unary }
    unary    := "-" unary | primary
    primary  := literal | NAME | NAME "." NAME | NAME "(" [ expr { "," expr } ] ")" | "(" expr ")"
    CMPOP    := "==" | "!=" | "<" | "<=" | ">" | ">="

All binary operators are left-associative. Comparisons do not chain: `a < b < c` (or a
comparison directly followed by another comparison, `is`, `in` or `between`) is SYNTAX.
`x not in (...)` means `not (x in (...))`; `x not between a and b` means
`not (x between a and b)`. In `between`, the `and` belongs to the `between`.

`NAME` alone is a column reference; `NAME . NAME` is a qualified column reference (only
meaningful in join conditions, section 6.6); `NAME ( ... )` is a function call.

### 4.2 Column references

A column reference names a column of the stage's input. A name that is not a column is a NAME
error. Name errors are found when a stage starts, before it processes any row (so they happen
even if the stage's input has no rows).

### 4.3 Errors at run time

A **TYPE** error happens when an operation receives a non-null value of a type it does not
accept. Type errors happen only when the offending operation is actually evaluated on such a
value (see the evaluation-order rules in 4.9). The query's result is then the error.

### 4.4 Arithmetic

If either operand is null the result is null (no type check is made).

* `a + b`, `a - b`:
  * int and int: int.
  * numbers, at least one dec: dec, exact, with scale = max of the two scales.
  * date + int, int + date: the date moved by that many days. date - int: moved back.
  * date - date: int, the number of days from b to a (`@2024-03-01 - @2024-02-28` is 2).
  * anything else: TYPE.
* `a * b`: numbers only (else TYPE). int * int is int. Otherwise dec with scale = scale(a) +
  scale(b), exact; if that scale exceeds 6, the result is rounded to scale 6, half even.
* `a / b`: numbers only (else TYPE). The result is always a dec of scale 6: the exact quotient
  rounded to scale 6, half even. If b is zero (of any scale) the result is null.
* `a // b`, `a % b`: int only (else TYPE, also for dec). Floor division and the matching
  remainder: `a // b` is the largest integer not above a/b, and `a % b` = a - b*(a // b) (so the
  remainder has the sign of b): `7 // -2` is -4, `7 % -2` is -1, `-7 % 2` is 1. If b is 0 the
  result is null.
* `-a`: int or dec (keeping its scale); else TYPE.
* `a ++ b`: text concatenation of the **text forms** of a and b (4.8 `to_text`). Any non-null
  value is accepted.

### 4.5 Comparisons

If either operand is null the result is null (no type check). Otherwise the operands must be
**comparable**: two numbers (compared by exact value, so `1.5 == 1.50` and `2 == 2.0` are
true), two texts (compared character by character by code point, so `"B" < "a"` is true and
comparison is case-sensitive), two dates, or two bools (false < true). Anything else is TYPE.

* `x is null` is true when x is null, else false; `x is not null` the opposite. Never null.
* `x in (e1, ..., ek)`: evaluate x and every ei (left to right). If x is null the result is
  null. Otherwise compare x with every non-null ei using `==` (a non-comparable item is TYPE).
  If any equals x: true. Otherwise, null if some ei was null, else false.
* `x between lo and hi`: evaluate x, lo, hi; compute P = (x >= lo) and Q = (x <= hi) as
  comparisons (each null if one of its operands is null; both comparisons are made, so either
  can raise TYPE); the result is P and Q under the rule for `and` in 4.6.

### 4.6 Logic

Operands of `and`, `or`, `not` must be bool or null (else TYPE). Three-valued logic:

* `not`: true -> false, false -> true, null -> null.
* `a and b`: false if either is false; else null if either is null; else true.
* `a or b`: true if either is true; else null if either is null; else false.

**Short circuit.** `and` evaluates its left operand first; if it is false, the right operand
is not evaluated and the result is false. `or` evaluates its left operand first; if it is
true, the right operand is not evaluated and the result is true. Otherwise the right operand
is evaluated.

### 4.7 Where booleans are required

`where` conditions, join conditions, the condition of `if(...)` and the argument of
`count_if(...)` must evaluate to bool or null (else TYPE). Only **true** counts as satisfied;
false and null do not.

### 4.8 Scalar functions

Unless stated otherwise, a function evaluates all its arguments left to right, returns null if
any argument is null, and raises TYPE if an argument has a type not listed. Calling a function
with the wrong number of arguments is SYNTAX (also for aggregate and window functions). An
unknown function name is NAME.

| function | arguments | result |
|---|---|---|
| `upper(s)`, `lower(s)` | text | the text with ASCII letters changed to upper/lower case |
| `len(s)` | text | int, the number of characters |
| `trim(s)` | text | the text without leading and trailing space characters (only `" "`) |
| `substr(s, start, n)` | text, int, int | the characters at positions start .. start+n-1 (positions counted from 1), keeping only positions 1..len(s). If start < 1 the positions before 1 are simply dropped: `substr("hello", -1, 4)` covers positions -1..2 and is `"he"`. Empty text if no position remains (also when n <= 0). |
| `replace(s, from, to)` | text x3 | every non-overlapping occurrence of `from`, scanning left to right, replaced by `to`. If `from` is empty, s unchanged. |
| `contains(s, t)` | text, text | bool: t occurs in s (case-sensitive) |
| `starts_with(s, t)` | text, text | bool |
| `coalesce(e1, ..., ek)` | any | **lazy**: evaluates e1, e2, ... in order and returns the first non-null value without evaluating the rest; null if all are null |
| `if(c, a, b)` | bool/null, any, any | **lazy**: evaluates c (TYPE if not bool or null); if c is true evaluates and returns a, otherwise (false or null) evaluates and returns b. Never evaluates both. |
| `greatest(e1, ..., ek)`, `least(...)` | any | evaluates all; ignores nulls; the largest (smallest) of the rest by the **sort order** (6.8), the first one in argument order winning ties; null if all are null. Values that are not comparable raise TYPE. |
| `round(x, n)` | int or dec, int | n must be 0..6 (else TYPE). An int is returned unchanged. A dec is rounded to scale n **half away** (the result has scale n, even when that raises the scale). |
| `abs(x)` | int or dec | absolute value, same scale |
| `year(d)`, `month(d)`, `day(d)` | date | int |
| `weekday(d)` | date | int, Monday = 1 ... Sunday = 7 |
| `month_start(d)` | date | the first day of d's month |
| `add_months(d, n)` | date, int | the date n months later (n may be negative), with the day of month kept, but lowered to the last day of the target month if it does not exist there: `add_months(@2024-01-31, 1)` is 2024-02-29 |
| `to_text(x)` | any | the **text form**: exactly how the value is written in output (section 2): `to_text(1.50)` is `"1.50"`, `to_text(true)` is `"true"`, a date `"2024-03-01"`, a text itself |
| `to_int(x)` | int, dec or text | int unchanged; dec truncated toward zero (`-2.7` -> -2); text: if it matches optional spaces, an optional `+` or `-`, digits, optional spaces, that integer, otherwise null |
| `to_dec(x, s)` | int, dec or text; int | s must be 0..6 (else TYPE). The value as a dec rounded to scale s **half even**. A text must match optional spaces, optional sign, digits, optionally `.` and digits, optional spaces (else the result is null); it is read as a dec with the scale it is written with, then rounded. |

### 4.9 Evaluation order

Within one expression, operands are evaluated left to right, except where 4.6 and 4.8 say
something is not evaluated. Rows are processed in their order, stages one after another, and
within a `derive` the assignments left to right for each row (section 6.3). The first error
that happens ends the query.

---------------------------------------------------------------------------------------

## 5. Aggregate functions

Aggregate functions may appear only inside the `agg` items of a `group` stage (6.7); anywhere
else (and inside another aggregate's arguments) their name is an unknown function (NAME).
Their arguments are row expressions, evaluated for every row of the group in the group's row
order. Below, "the values" are the argument's values over the group's rows.

| aggregate | result |
|---|---|
| `count()` | int: the number of rows |
| `count(x)` | int: the number of non-null values |
| `count_distinct(x)` | int: the number of distinct non-null values (equality as in 6.7: numbers by value) |
| `count_if(c)` | int: the number of rows where c is true (c must be bool or null, else TYPE) |
| `sum(x)` | null if there are no non-null values. Every non-null value must be a number (else TYPE). If all are int: their int sum. Otherwise a dec, the exact sum, with scale = the largest scale among the values (ints count as scale 0). |
| `avg(x)` | null if no non-null values; numbers only (else TYPE). The exact mean of the non-null values (sum / count) rounded to scale 6 half even; always a dec of scale 6. |
| `min(x)`, `max(x)` | the smallest/largest non-null value by the sort order (6.8); null if none; among equal values the first in row order wins |
| `first(x)`, `last(x)` | the value for the group's first/last row (which may be null); null for an empty group |
| `median(x)` | sort the non-null values by the sort order (6.8); with k values, the one at position (k+1) div 2 counting from 1 (the lower middle for even k). Null if none. |
| `string_agg(x, sep)` | sep must be a text literal (else SYNTAX). The text forms of the non-null values, in row order, joined with sep. Null if there are none. |

---------------------------------------------------------------------------------------

## 6. Stages

Each stage takes a table (a list of column names, all different, and a list of rows in order)
and produces one. The result's column order and row order are part of the result.

### 6.1 from

`from NAME`: the table or let NAME, unchanged.

### 6.2 where

`where EXPR`: keeps, in order, the rows for which EXPR is true.

### 6.3 derive

`derive N1 = E1, N2 = E2, ...`: for each row, evaluates E1 and sets column N1, then E2 and sets
N2, and so on; later expressions see the columns set by earlier ones (for that row). If Ni is
an existing column, its values are replaced in place (the column keeps its position);
otherwise a new column is appended at the right end. Name resolution for Ei is against the
columns as they are after N1 .. N(i-1) were added.

### 6.4 select, drop, rename

* `select ITEM, ...` where each ITEM is `NAME` (keep that column) or `NAME = EXPR` (compute it):
  the result has exactly these columns in this order. All expressions see the input columns.
  Two items with the same name is NAME.
* `drop N1, N2, ...`: removes those columns (NAME if one does not exist).
* `rename A as B, C as D, ...`: renames columns, pair by pair, each pair applied to the result
  of the previous one. NAME if A does not exist, or if B already exists (and is not A).

### 6.5 sort and take

* `sort K1, K2, ...` where each key is a column name, optionally preceded by `-` for descending
  order. Rows are ordered by K1, ties by K2, and so on, using the sort order of 6.8 (reversed
  for a `-` key: descending puts nulls last). The sort is **stable**: rows equal on all keys
  keep their input order. Keys are column names only, not expressions.
* `take N` or `take N offset M` (int literals): skip the first M rows (default 0), then keep at
  most N rows.

### 6.6 join

`join SOURCE [as ALIAS] on EXPR [kind KIND]` with KIND one of `inner` (the default), `left`,
`semi`, `anti`. ALIAS defaults to the source's name.

Inside EXPR, a bare column name refers to a column of the **left** input (the stage's input),
and `ALIAS.NAME` refers to column NAME of the right source. A bare name that is not a left
column is NAME (even if the right source has such a column); a qualifier other than ALIAS, or
`ALIAS.NAME` with NAME not a right column, is NAME.

For each left row in order, EXPR is evaluated against each right row in the right source's
order:

* `inner`: one output row (left values, then right values) for each right row where EXPR is
  true, in right-row order.
* `left`: as inner; a left row with no matching right row produces one output row with nulls
  for all right columns.
* `semi`: the left row (left columns only), once, if at least one right row matches.
* `anti`: the left row (left columns only) if no right row matches.

For `semi` and `anti`, EXPR is evaluated against the right rows in order only until the first
match; for `inner` and `left` it is evaluated against every right row.

Columns of an inner or left join: the left columns, then the right source's columns in their
order. A right column whose name is already used by a left column is renamed `ALIAS_NAME` (an
underscore between); if that name is also already used, NAME.

### 6.7 group

    group KEY1, KEY2, ... agg A1 = E1, A2 = E2, ...

Each KEY is `NAME` (an input column) or `NAME = EXPR` (a computed key, with expression over the
input columns). The `agg` part is optional; the key list may be empty (`group agg ...`).

Rows are split into groups by their key values. Two key tuples are the same group when every
pair of values is **equal for grouping**: both null; or two numbers with the same value (`0.1`
and `0.10` and `0.100` are one group; an int 2 and a dec 2.00 too); or two values of the same
type that are equal (texts case-sensitively). Groups are output in the order of their first
row in the input, and each group's rows keep their input order. The key values written for a
group are those of the group's **first row** (so the group of `0.1` and `0.10` shows whichever
came first).

Order of evaluation: first the key values of every input row (rows in order), then, for each
group in output order, A1, A2, ... left to right.

The output columns are the key names, then A1, A2, ... (two output columns with the same name
is NAME). Each Ai is an expression evaluated once per group, which may contain:

* aggregate calls (section 5) whose arguments are expressions over input columns;
* bare names of **key** columns (the group's key value); any other bare column name is NAME;
* literals, operators and scalar functions around these.

With no keys, the whole input is one group, and there is one output row **even if the input
has no rows** (then `count()` is 0 and `sum(x)` is null). With keys and no input rows there are
no output rows.

### 6.8 The sort order

Used by `sort`, the `order` of `window`, `min`, `max`, `median`, `greatest`, `least`:

* null is smaller than every non-null value;
* numbers by exact value (an int and a dec compare by value; equal values tie);
* texts by **collation**: first compare the texts with ASCII letters lower-cased, character
  by character by code point (a proper prefix comes first); if those are equal, compare the
  original texts by code point. So `"apple" < "Banana" < "banana"`, and only identical texts
  tie;
* dates chronologically; bools false before true;
* two non-null values that are not comparable (4.5) raise TYPE.

Note that the comparison operators (`<` and so on) compare texts by plain code point, not by
collation.

### 6.9 distinct

`distinct` keeps the first row of each set of rows that are equal (for grouping, 6.7) on all
columns. `distinct N1, N2, ...` keeps the first row of each set of rows equal on those columns,
and keeps all columns. Row order is kept.

### 6.10 window

    window [partition P1, P2, ...] [order K1, -K2, ...] compute W1 = F1(...), W2 = F2(...), ...

Rows are split into partitions by the P columns (equality for grouping; no `partition` means
one partition holding all rows). Inside each partition the rows are put in **window order**:
sorted by the `order` keys exactly like `sort` (stable, so rows equal on the keys keep their
input order; no `order` keeps input order). Each Wi = Fi(...) is a window function computed for
every row; the **output keeps the input row order and the input columns**, with each Wi set
like `derive` does (replacing an existing column in place, or appended). All Fi arguments refer
to the stage's **input** columns (a Wi cannot use another Wi of the same stage).

Two rows are **peers** if they are in the same partition and tie on every `order` key.

| window function | value for a row |
|---|---|
| `row_number()` | its 1-based position in window order |
| `rank()` | 1 + the number of rows of the partition that come before it and are not its peers (so peers share a rank, and the next rank skips) |
| `dense_rank()` | 1 + the number of distinct peer groups before its own |
| `running_sum(x)` | the `sum` (as in section 5) of x over the partition's rows from the first in window order up to and including this row (row by row, not by peer group); null while all those values are null |
| `lag(x, n)` | x evaluated on the row n positions earlier in window order; null if there is none. n must be an int literal (else SYNTAX). `lag(x, 0)` is x. |
| `lead(x, n)` | the same, n positions later |
| `part_sum(x)` | the `sum` of x over the whole partition |
| `part_count()` | the number of rows in the partition |

### 6.11 append

`append SOURCE`: the rows of SOURCE are added after the input's rows. SOURCE must have exactly
the same column names in the same order (else NAME). Types are not checked.

---------------------------------------------------------------------------------------

## 7. Output and answer

The **output text** of a result is:

* one header line: the column names joined with `|`;
* one line per row: the values in output form (section 2; null as `NULL`) joined with `|`;
* every line, the last included, ends with `\n`.

A text value is written as is (the data contains no `|` or line breaks).

The **answer** for a query is `ROWS:HASH` where ROWS is the number of rows (not counting the
header) and HASH is the first 16 lowercase hex digits of the SHA-256 of the output text encoded
as UTF-8. Example: an output of `a|b\n1|x\n` gives `1:` followed by the first 16 hex digits
of SHA-256(`a|b\n1|x\n`).

If the query fails, its answer is `ERROR KIND` with KIND one of `SYNTAX`, `NAME`, `TYPE`: the
first error that happens. SYNTAX errors are found first (the whole file is parsed before
anything runs), then the let-name checks of 3.2, then evaluation proceeds as described in
sections 3 to 6, and the first NAME or TYPE error it meets is the answer.

---------------------------------------------------------------------------------------

## 8. The examples folder

`data/examples/` holds worked queries over the same tables: `E.tq` (the query), `E.out` (its
full output text) and `E.answer` (its answer line).
