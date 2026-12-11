# Brook: language specification

Brook is a small dynamically typed scripting language. The `brook` package
compiles Brook source text to bytecode and runs it on a stack machine. This
document is authoritative: where the code, its docstrings or comments, or the
tests disagree with it, this document wins.

## 1. Running programs

`brook.driver.run_source(source, step_limit=200000, max_depth=200,
optimize=True)` compiles and runs a program and returns its **output lines**, a
list of strings: one line per `print` call. When compiling fails nothing runs
and the list holds only the error line. When the program fails while running,
the lines printed before the failure are kept and the error line is appended.
An error line reads

    error: <message> (line <N>)

where `N` is the source line of the construct that failed (1-based). For a run
time error this is the line of the operator, call, index or statement that
failed. `run_text(source)` returns the same lines joined with `" | "`.

The stages are: lexer (section 2), parser (3), resolver (4), constant folder
(6, skipped when `optimize` is false), compiler and virtual machine (7).
Builtins are in section 8. Running a program with and without `optimize` must
give the same output.

## 2. Lexical structure

- Whitespace (space, tab, carriage return, newline) separates tokens. `#`
  starts a comment that runs to the end of the line.
- A **name** starts with a letter or `_` and continues with letters, digits and
  `_`. These names are keywords: `let const fn return if elif else while for in
  break continue true false nil and or not`.
- An **integer** literal is decimal digits, or `0x` / `0X` followed by
  hexadecimal digits. Single underscores may separate digits (`1_000_000`); an
  underscore may not end a number, follow another underscore or touch the
  decimal point.
- A **float** literal has a decimal point followed by at least one digit
  (`3.25`), an exponent (`2e3`, `1.5E-4`), or both. `3.` is the integer `3`
  followed by `.`, which is not a Brook token. `7e` is the integer `7` followed
  by the name `e`.
- A **string** literal is enclosed in double quotes and may not contain a raw
  newline. Escapes:

  | escape | character |
  |--------|-----------|
  | `\n` | newline |
  | `\t` | tab |
  | `\\` | backslash |
  | `\"` | double quote |
  | `\0` | the NUL character (code point 0) |
  | `\u{X}` | the character whose code point is `X`, written in **hexadecimal** (1 to 6 hex digits, either case): `\u{41}` is `A`, `\u{e9}` is `é` |

  Any other character after a backslash is an error (`unknown escape \q`).
- Operators and punctuation: `+ - * / // % ** = += -= *= /= //= %= **= == != <
  <= > >= ( ) [ ] { } , ; :`. The lexer always takes the longest operator that
  matches (`**=` before `**` before `*`).

A character that starts no token is an error (`unexpected character '$'`).

## 3. Syntax

### 3.1 Statements

    let NAME = EXPR;            const NAME = EXPR;
    NAME = EXPR;                NAME op= EXPR;          (op is + - * / // % **)
    EXPR[EXPR] = EXPR;          EXPR[EXPR] op= EXPR;
    EXPR;
    fn NAME(PARAMS) { ... }
    if EXPR { ... } elif EXPR { ... } else { ... }      (elif and else optional)
    while EXPR { ... }
    for NAME in EXPR { ... }
    break;  continue;  return;  return EXPR;
    { ... }

Bodies are always braced. Parameter names in one function must differ.

### 3.2 Expressions and precedence

From loosest to tightest:

| level | operators | notes |
|-------|-----------|-------|
| 1 | `or` | left associative |
| 2 | `and` | left associative |
| 3 | `not` | prefix |
| 4 | `== != < <= > >=` | **not chainable**: `a < b < c` is a syntax error |
| 5 | `+ -` | left associative |
| 6 | `* / // %` | left associative |
| 7 | unary `-` | prefix |
| 8 | `**` | **right associative**; its right operand is a level 7 expression |
| 9 | call `f(a, b)`, index `x[i]`, slice `x[a:b]` | postfix, left to right |

So `-2 ** 2` is `-(2 ** 2)`, `2 ** 3 ** 2` is `2 ** (3 ** 2)`, and `2 ** -1` and
`2 ** -x ** 2` (that is `2 ** (-(x ** 2))`) are valid.

Primary expressions: number, string, `true`, `false`, `nil`, a name, `(EXPR)`,
a list `[a, b]`, a map `{k: v, ...}` and an anonymous function `fn (PARAMS) {
... }`. Lists, maps and argument lists may end with a trailing comma. In a slice
either bound may be left out (`s[:2]`, `s[1:]`, `s[:]`); `s[]` is an error.

## 4. Names and scopes

- The program, every `{ }` body and every function body is a **scope**. A name
  is visible from its declaration to the end of its scope, including nested
  scopes and function bodies declared later in source order.
- `fn NAME` declarations are **hoisted**: the name is visible in its whole
  scope, so functions may call functions declared after them. Every other name
  must be declared before it is used, in source order; using it earlier is a
  compile error `undefined variable 'x'`.
- Declaring a name twice in one scope is an error (`'x' is already declared in
  this scope`). A nested scope may declare a name the enclosing scope already
  has (it shadows it).
- Builtins (section 8) live in a scope outside the program's scope, so a
  program may declare its own `len`.
- Only names declared with `let` (and function parameters) can be assigned. An
  assignment, plain or compound, to any other name is a **compile error**:
  `cannot assign to constant 'k'`, `cannot assign to function 'f'` or `cannot
  assign to builtin 'print'`.
- `break` and `continue` must be inside a loop of the same function; `return`
  must be inside a function. Otherwise compiling fails (`'break' outside a
  loop`, `'return' outside a function`).
- `for x in ...` declares `x` in the loop body's scope, which is created afresh
  for each iteration (section 7.2). `x` is not visible after the loop.

All of these checks happen before the program runs: a program that breaks any
of them prints nothing.

## 5. Values and operators

### 5.1 Types

`nil`, `bool` (`true`, `false`), `int` (unbounded), `float` (IEEE double),
`string` (immutable), `list` (mutable), `map` (mutable) and `function`
(user functions and builtins). `type(v)` returns these names.

**Truthiness**: `nil`, `false`, `0`, `0.0`, `""`, `[]` and `{}` are false;
every other value is true.

### 5.2 Arithmetic

Booleans are not numbers: `true + 1` is an error.

| expression | result |
|------------|--------|
| `a + b`, `a - b`, `a * b` | int when both are ints, otherwise float |
| `a / b` | always a float |
| `a // b` | floor of the quotient: rounds **toward negative infinity** (`-7 // 2` is `-4`, `7 // -2` is `-4`); int for two ints |
| `a % b` | `a - b * (a // b)`: the result has the sign of `b` (`-7 % 3` is `2`, `7 % -3` is `-2`) |
| `a ** b` | int when both are ints and `b >= 0` (so `5 ** 0` is the int `1`); otherwise a float (`2 ** -1` is `0.5`) |

`/`, `//` and `%` with a zero divisor fail with `division by zero` (`modulo by
zero` for `%`); `0 ** b` with negative `b` fails with `division by zero`; a
negative number to a non-integer power fails.

`+` also joins two strings or two lists into a new one. `*` repeats a string or
list by an int count on either side; a count below 1 gives an empty one.
Other operand types fail, for example `cannot add string and int`,
`cannot multiply list and float`, `cannot negate a string`.

### 5.3 Comparison, equality and logic

`< <= > >=` compare two numbers, or two strings by code point; anything else
fails with `cannot compare X and Y`.

`==` and `!=` never fail. Two values are equal when:

- both are numbers with the same value (`1 == 1.0` is true; `true == 1` is false);
- both are strings with the same characters, or both are bools, or both nil;
- both are lists of the same length whose items are pairwise equal;
- both are maps with **the same set of keys, each mapped to equal values; the
  order of the keys does not matter**;
- they are the same function.

`a and b` evaluates `a`; if it is false, the result is `a` itself, otherwise
the result is `b`. `a or b` evaluates `a`; if it is true, the result is `a`,
otherwise `b`. The right side is not evaluated when the left decides. `not a`
is `true` or `false`.

### 5.4 Indexing, slicing and maps

- `s[i]` on a list or string: `i` must be an int; a negative `i` counts from
  the end (`-1` is the last item). Out of range fails (`list index out of
  range`, `string index out of range`).
- `s[a:b]`: missing `a` means 0 and missing `b` means the length; a negative
  bound has the length added; then both are clamped to `0 .. length`. If `a >=
  b` the result is empty. Slicing never fails for int bounds.
- Map keys may be `nil`, ints or strings; any other key fails (`a float cannot
  be a map key`, `a bool cannot be a map key`). Maps keep insertion order;
  assigning to an existing key keeps its position. Reading a missing key fails
  (`key not found: "k"`).
- `xs[i] = v` replaces an item of a list (out of range fails) or sets a map
  key. Strings cannot be changed (`strings cannot be changed in place`).

### 5.5 How values print

`print` and `str` show values as follows:

- `nil`, `true`, `false`; ints in decimal.
- Floats as the **shortest decimal text that reads back as the same double**,
  always with a decimal point or an exponent: `2.0`, `0.1`,
  `0.30000000000000004`, `0.3333333333333333`, `1e+16`, `1e-07`, `inf`, `-inf`,
  `nan`. (This is Python's `repr` of a float.)
- Strings print as their characters. **Inside a list or map** a string is shown
  quoted, with `\\`, `\"`, newline and tab escaped as `\\`, `\"`, `\n`, `\t`.
- Lists as `[a, b]`, maps as `{"k": v, 1: w}` in insertion order.
- Functions as `<fn NAME>` (`<fn <anonymous>>` for `fn (...) {}` expressions) and
  builtins as `<builtin NAME>`.

## 6. Constant folding

When `optimize` is on, expressions whose operands are all literals are replaced
by their value before compiling: arithmetic, comparisons, unary `-` and `not`,
and `and`/`or` whose left side is a literal. Folding **must not change what a
program does**: a folded expression has exactly the value it would have had at
run time (same type, same rules from section 5), and an expression that would
fail at run time is not folded, so that the run time error is reported, with
its line, when that code runs.

## 7. Execution

### 7.1 Evaluation

Operands, arguments, list items and map entries are evaluated left to right.
Each literal in the source keeps its own type and value when compiled: `1`,
`1.0` and `true` are three different constants, and so are `0`, `0.0` and
`false`.

In a compound index assignment `t[i] op= v`, `t` and `i` are each **evaluated
once**, in that order; then the current item is read, `v` is evaluated, and the
result is stored back.

### 7.2 Scopes at run time

Every block runs in a new scope. A function value captures the scope it is
created in (a closure); assignments through it change the captured variable.
A `for` loop evaluates its iterable once, then for each item creates a fresh
scope, declares the loop variable in it and runs the body there, so a closure
created in the body sees that iteration's value. `while` bodies also get a
fresh scope on each pass.

`break` leaves the loop. `continue` ends the current pass: in a `while` loop the
condition is evaluated next; in a `for` loop the next item is taken. Neither
affects any scope outside the loop.

A `for` loop over a **list iterates over the items the list had when the loop
started**: items pushed or removed during the loop do not change which items
the loop visits. A string is iterated by characters, a map by its keys as they
were when the loop started (in insertion order). Other values fail
(`cannot iterate over a int`).

### 7.3 Calls and limits

A call checks the number of arguments (`f() takes 1 argument(s), got 2`;
builtins: `len() got 0 argument(s)`). A function without `return` (or with a
bare `return;`) returns `nil`.

At most `max_depth` (default 200) call frames may be active at once, and the
top-level program is one of them: with the default, the program may be 199
calls deep, and a call that would make a 201st frame fails with `stack
overflow`. A program may execute at most `step_limit` (default 200,000)
bytecode instructions; the next one fails with `step limit exceeded`.

## 8. Builtins

Arguments in brackets are optional. A builtin given an argument of the wrong
type fails with a message naming the builtin.

| builtin | result |
|---------|--------|
| `print(a, ...)` | one output line: the arguments shown as in 5.5, separated by single spaces; returns nil |
| `len(x)` | length of a string, list or map |
| `str(x)` | `x` shown as in 5.5 |
| `int(x)` | an int; floats are truncated toward zero (`int(-3.9)` is `-3`); a string must be an optional sign and decimal digits, surrounding whitespace allowed |
| `float(x)` | a float, from a number or from a string holding a decimal number (optional sign, digits, optional fraction and exponent) |
| `type(x)` | the type name (5.1) |
| `range(n)`, `range(a, b[, step])` | list of ints from `a` (default 0) up to but not including `b`, by `step` (default 1, may be negative, not 0); at most 1,000,000 items |
| `push(list, x)` | appends `x` in place, returns nil |
| `pop(list)` | removes and returns the last item; fails on an empty list |
| `keys(map)`, `values(map)` | lists in insertion order |
| `join(list[, sep])` | the items shown as by `str`, joined with `sep` (default `""`) |
| `split(s[, sep])` | without `sep`: the words of `s`, split at **runs of whitespace**, with no empty strings (`split("  a  b ")` is `["a", "b"]`); with `sep`: split at every occurrence of `sep`, keeping empty strings (`split("a,,b", ",")` is `["a", "", "b"]`); `sep` may not be empty |
| `upper(s)`, `lower(s)` | case conversion |
| `abs(x)` | absolute value |
| `min(...)`, `max(...)` | of one list argument, or of two or more arguments; all numbers or all strings; the first of equal candidates |
| `sum(list)` | sum of numbers, `0` for an empty list |
| `sorted(list)` | a new ascending list; all numbers or all strings; equal items keep their order |
| `reversed(x)` | a new reversed list or string |
| `contains(c, x)` | list: some item `== x`; map: some key `== x`; string: `x` is a substring |
| `round(x[, d])` | `x` rounded to `d` decimals (default 0, never negative), **halves rounded away from zero** (`round(2.5)` is `3`, `round(-2.5)` is `-3`, `round(0.125, 2)` is `0.13`). For a float, the digits rounded are those `str(x)` shows, so `round(1.005, 2)` is `1.01`. Without `d`, or with `d = 0`, the result is an int; otherwise a float |
| `chr(i)`, `ord(c)` | code point conversions |
| `format(f, ...)` | see 8.1 |

### 8.1 format

`format(f, a, b, ...)` replaces each `{...}` placeholder in `f` with the next
argument. `{{` and `}}` stand for literal braces. There must be exactly as many
arguments as placeholders (`not enough arguments for format string`, `too many
arguments for format string`). A placeholder is `{}` or `{:SPEC}` with SPEC

    [align][0][width][.Nf]

- `.Nf` shows a number with exactly `N` decimals, **halves rounded away from
  zero, applied to the digits `str(x)` shows** (as `round`): `format("{:.2f}",
  2.675)` is `2.68` and `format("{:.2f}", 1.005)` is `1.01`. A non-number
  fails.
  Without `.Nf` the argument is shown as by `str`.
- `width` is a minimum width in characters. Text already that wide is not cut.
- `align`: `<` left, `>` right, `^` centred (when the padding is odd, the extra
  space goes on the **right**). **Without an align, numbers are aligned right
  and everything else left.**
- `0` before the width pads a number with zeros between its sign and its
  digits (`{:05}` of `-42` is `-0042`); for other values it is ignored.

Any other SPEC fails with `bad format spec '{:x}'`.
