# KESTREL-16: assembler and cycle-counting emulator

This document specifies KAS, the assembler for the KESTREL-16 machine, and KEM, the
emulator that runs what KAS produces and counts machine cycles. Everything you need is
here; there is no other documentation. Where this document says "must", the behaviour is
required for the answer to come out right.

A **program** is a source file `NAME.kas`. It may have an input queue `NAME.in` beside it
(see 9.6). To run a program: assemble it (sections 2 to 8), load the image into memory, run
it from the entry address until it stops (sections 9 to 13), and produce its **answer line**
(section 14).

Numbers written `0x...` in this document are hexadecimal. "Word" always means a 16-bit
unsigned value 0..65535. "Reduce" a value means take it modulo 65536 (so -1 reduces to 65535).

---------------------------------------------------------------------------------------

## 1. Overview of the machine

* Memory: 65536 words, addresses 0x0000 to 0xFFFF. Addresses wrap: the address after 0xFFFF
  is 0x0000. Before loading, every word is 0.
* Registers R0 to R7, each a word. `SP` is another name for R7 (the stack pointer).
* PC, a word: the address of the next instruction.
* Flags: C (carry/borrow), Z (zero), N (negative), V (overflow), IE (interrupt enable).
* A data cache (section 12.3), a timer (section 13), an input queue and an output byte stream.

---------------------------------------------------------------------------------------

## 2. Source format

### 2.1 Lines

The source is split into lines at `\n`. (A final `\n` at the end of the file does not start
an extra line.) Lines are numbered from 1. Each line is:

    [label: ...] [statement] [; comment]

* A comment starts at the first `;` that is not inside a string literal (`"..."`) or a
  character literal (`'...'`) and runs to the end of the line. It is ignored.
* Spaces and tabs separate things and are otherwise insignificant (except inside literals).
* A line may be empty or hold only labels.

### 2.2 Names

* A **global name** matches `[A-Za-z_][A-Za-z0-9_]*`.
* A **local name** is a dot followed by a global name, e.g. `.loop` (see 2.4).
* A **numeric label** is a single digit `1` to `9` (see 2.5).
* Names are case-sensitive: `Loop` and `loop` are different symbols.
* Mnemonics (`MOV`, `mov`, `Mov`), directive names (`.ORG`, `.org`) and register names
  (`R0`..`R7`, `SP`, any case) are **not** case-sensitive.
* Register names, in any case, are reserved: they cannot be used as labels, `.equ` names or
  macro names (error SYNTAX for labels and `.equ` names, MACRO for macro names), and cannot
  appear inside an expression (error SYNTAX). `lo` and `hi` (any case) are reserved for the
  functions in 3.5 and cannot be used as symbols.

### 2.3 Labels

A label is a name followed by a colon at the start of a line, optionally preceded by
whitespace. A line may carry several labels (`a: b: NOP`). Each label is defined with the
value of the **location counter** (2.6) at the start of the line, i.e. the address of the first
word that the line's statement emits (or would emit). Labels are not allowed on lines whose
statement is `.macro`, `.endm`, `.if`, `.else` or `.endif` (error SYNTAX).

Symbols (labels and `.equ` names) share one namespace. Defining the same symbol twice is
error DUPLICATE_SYMBOL. Every symbol's value is stored reduced (0..65535).

### 2.4 Scope of local names

The **current scope** is the most recent global label defined (with a colon) earlier in the
expanded source (section 6 explains expansion). It is the empty string before the first global
label. Only global labels change the scope: `.equ` definitions, local labels and numeric labels
do not.

A local name `.x`, whether being defined or referenced, stands for the symbol named
`<scope>.x`, where `<scope>` is the current scope at that line. For example after `main:`,
`.loop` means `main.loop`. A reference may also spell the full name, `main.loop`, from
anywhere. (A full dotted name cannot be used to define a label.)

### 2.5 Numeric labels

`1:` to `9:` may be defined any number of times. They are referenced in expressions as `Nb`
(backward) or `Nf` (forward), e.g. `1b`, `3f`. Positions are counted in the expanded source
(after macro expansion and conditional assembly), one position per line:

* `Nb` refers to the nearest definition of `N` at or before the referencing line. A definition
  on the same line as the reference counts (labels come first on a line).
* `Nf` refers to the nearest definition of `N` strictly after the referencing line.
* If there is no such definition the reference is undefined (UNDEFINED_SYMBOL in pass 2,
  NOT_YET_DEFINED in pass 1; see 8).

### 2.6 The location counter

The location counter starts at 0x0000. Each statement that emits words places them at the
location counter and advances it by the number of words emitted. If a statement would place a
word beyond address 0xFFFF the error is SYNTAX. If two statements place words at the same
address (after `.org` moves backwards), the later statement's word wins.

---------------------------------------------------------------------------------------

## 3. Expressions

### 3.1 Values

Expressions are evaluated with unbounded (mathematical) integers. Only when a value is stored
(into a word, a symbol or the location counter) is it reduced. So `-1 < 0` is 1, and
`0xFFFF + 1` is 65536 until stored, when it becomes 0.

### 3.2 Literals

* Decimal: `[0-9][0-9_]*` (underscores are ignored). A decimal literal immediately followed by
  a letter or underscore is a SYNTAX error (`12ab`).
* Hexadecimal: `0x` or `0X` followed by hex digits and underscores: `0xFF_FF`.
* Binary: `0b` or `0B` followed by `0`, `1` and underscores: `0b1010_0001`.
* Character: one character or one escape between single quotes: `'a'`, `'\n'`. Its value is
  the character's code (input files are ASCII). Escapes: `\n` 10, `\t` 9, `\\` 92, `\'` 39,
  `\"` 34, `\0` 0, `\xHH` the two-hex-digit value HH. Any other escape is SYNTAX.
* `$`: the address of the first word of the current statement (the location counter at the
  start of the line).

### 3.3 Operators

From lowest to highest precedence; all binary operators are left-associative:

| level | operators | meaning |
|---|---|---|
| 1 | `==` `!=` `<` `>` `<=` `>=` | comparison; result 1 if true, else 0 |
| 2 | `\|` | bitwise or |
| 3 | `^` | bitwise exclusive or |
| 4 | `&` | bitwise and |
| 5 | `<<` `>>` | shifts |
| 6 | `+` `-` | add, subtract |
| 7 | `*` `/` `%` | multiply, divide, remainder |
| 8 | unary `-` `+` `~` | negate, identity, bitwise not |

Parentheses group. Bitwise operators act on two's-complement infinite-precision integers
(`~x` is `-x-1`). `a / b` truncates toward zero; `a % b` is `a - b*(a/b)` (so it takes the sign
of `a`): `-7/2` is -3 and `-7%2` is -1. Division or remainder by zero is error DIV_ZERO.
`a >> n` is an arithmetic shift (`-8 >> 1` is -4). A shift count below 0 or above 63 is SYNTAX.

### 3.4 Symbols in expressions

A global name, local name, full dotted name or numeric reference stands for the symbol's
stored value (0..65535). Note that `.equ M, -1` stores 65535, so `M < 0` is 0.

### 3.5 Functions

`lo(e)` is `e & 0xFF`; `hi(e)` is `(e >> 8) & 0xFF`.

### 3.6 Literal-only expressions

An expression is **literal-only** if it contains no symbol, no numeric reference and no `$`:
only literals, operators, parentheses and `lo`/`hi`. This matters for quick immediates (7.3).

---------------------------------------------------------------------------------------

## 4. Directives

Directive names start with a dot and are case-insensitive. Operands are separated by commas
(commas inside parentheses, brackets or quotes do not separate).

| directive | effect |
|---|---|
| `.org e` | set the location counter to `e` (reduced). Pass-1 expression. |
| `.word e1, e2, ...` | emit one word per expression. At least one expression. |
| `.ascii "text"` | emit one word per character (its code, 0..255). |
| `.asciz "text"` | like `.ascii`, then one word 0. |
| `.pstr "text"` | emit the number of characters, then one word per character. |
| `.fill n, e` | emit `n` words each holding `e`. `n` is a pass-1 expression and must be 0..65536 (else SYNTAX); `e` is evaluated in pass 2, once per word, each time with `$` = the address of the statement's first word. |
| `.align n` | emit zero words until the location counter is a multiple of `n`. `n` is a pass-1 expression, at least 1 (else SYNTAX). |
| `.equ name, e` | define symbol `name` (global or local name) with value `e`. Pass-1 expression. |
| `.entry e` | the entry address (where execution starts). Evaluated in pass 2, so it may refer to later labels. At most one `.entry` (a second is SYNTAX). Without `.entry` the entry address is 0x0100. |
| `.macro`, `.endm` | section 5 |
| `.if`, `.else`, `.endif` | section 6 |

String literals use the same escapes as character literals (3.2). An empty string is allowed
(`.ascii ""` emits nothing; `.pstr ""` emits one word 0). A wrong number of operands is
BAD_OPERAND. An unknown directive is UNKNOWN_MNEMONIC.

A **pass-1 expression** is evaluated when pass 1 reaches its line and may only use symbols
defined on earlier lines of the expanded source (and numeric references `Nb` to earlier
definitions). A reference to anything else (even a symbol defined later) is error
NOT_YET_DEFINED.

---------------------------------------------------------------------------------------

## 5. Macros

### 5.1 Definition

    .macro NAME [p1[=default1], p2[=default2], ...]
    ...body lines...
    .endm

`NAME` is a global name and must not be a mnemonic, an alias or a register name (error MACRO).
Defining the same macro name twice is MACRO. Parameter names are global names; a default is
the text after `=` (trimmed); a parameter without `=` defaults to the empty text. The body
lines are stored as raw text (comments already removed) and are not examined until the macro
is invoked: a `.if` inside a body is evaluated at each invocation. The body ends at the first
`.endm`. A `.macro` line inside a body is error MACRO. A `.endm` outside a body is MACRO. A
missing `.endm` is MACRO (reported at the `.macro` line). A macro must be defined before it is
invoked; a statement naming a macro not yet defined is UNKNOWN_MNEMONIC.

Macro names are case-sensitive. When a statement's first word is looked up, the order is:
directive (starts with a dot), mnemonic or alias (case-insensitive), macro name
(case-sensitive), otherwise UNKNOWN_MNEMONIC.

### 5.2 Invocation

    [labels:] NAME arg1, arg2, ...

Labels on the invocation line are defined first, as usual (with the location counter at that
point). Arguments are split at top-level commas (not inside parentheses, brackets or quotes)
and trimmed. More arguments than parameters is MACRO. A missing or empty argument takes the
parameter's default.

Each invocation gets an **invocation number**: 0 for the first invocation in the whole
assembly, 1 for the next, and so on, counted in the order invocations begin (an invocation
inside a body is numbered when the expansion reaches it, so an outer invocation has a smaller
number than the ones inside it).

Expansion is textual. In every body line, each occurrence of a backslash followed by a
maximal run of name characters `[A-Za-z_][A-Za-z0-9_]*` is replaced by the argument when that
run is a parameter name; `\@` is replaced by the invocation number in decimal. Any other
backslash sequence is left unchanged. This replacement happens everywhere in the line,
including inside string and character literals. Example: with a parameter `msg`, the body line
`.asciz "\msg!"` invoked with `hello` becomes `.asciz "hello!"`; with no parameter named `n`,
`"a\n"` is left alone.

The substituted lines are then processed exactly as if they appeared in the source at the
invocation (they may define labels, invoke macros including the same macro, contain `.if`
blocks). Nesting deeper than 64 active invocations is MACRO. A `.if` opened inside a body must
be closed inside the same body; otherwise the error is COND, reported at the invocation line. Likewise
a `.else` or `.endif` in a body cannot close a block opened outside that body: it is COND.

### 5.3 Line numbers inside macros

Every statement produced by an expansion carries the line number of the **outermost**
invocation in the original source file. That is the line number used in error reports.

---------------------------------------------------------------------------------------

## 6. Conditional assembly and expansion

    .if e
    ...
    .else          (optional)
    ...
    .endif

`e` is a pass-1 expression. If it is non-zero the lines up to `.else` (or `.endif`) are
assembled and the lines between `.else` and `.endif` are skipped; if it is zero, the opposite.
Blocks nest. In a skipped region nothing is examined except lines whose first word is `.if`,
`.else` or `.endif` (to track nesting; a nested `.if` in a skipped region is not evaluated, and
its whole block is skipped). Macro definitions inside a skipped region are skipped too.
`.else` or `.endif` without an open `.if`, or a second `.else` in one block, is COND. A `.if`
not closed at the end of the file is COND, reported at the `.if` line.

The **expanded source** is the sequence of lines that are actually assembled: source lines
with macro invocations replaced by their (recursively) expanded bodies and skipped regions
removed. Lines that are `.if`/`.else`/`.endif`/`.macro`/`.endm` lines or body lines being
collected are not part of it. Numeric-label positions and the scope rule are defined over this
sequence; a macro invocation line counts as one position (its labels are defined there), and
the body lines follow it.

---------------------------------------------------------------------------------------

## 7. Instructions

### 7.1 Syntax

    MNEMONIC [operand [, operand]]

Operand shapes:

| shape | written as |
|---|---|
| `Ra` | a register |
| `src` | any operand form in 7.2 |
| `mem` | a memory operand form (modes 2 to 6) |
| `tgt` | any operand form in 7.2, or a **bare expression** (no `#`, no brackets, not a register), which means the same as `#expr` but always uses mode 1 (never quick) |

### 7.2 Operand forms (the mode field M)

| M | form | value / effective address |
|---|---|---|
| 0 | `Rb` | value is Rb |
| 1 | `#e` | value is `e` (in an extension word) |
| 2 | `[Rb]` | effective address (EA) = Rb |
| 3 | `[Rb+e]` or `[Rb-e]` | EA = Rb + d, reduced, where d (extension word) is the value of the text after the register **including its sign**, parsed as an expression whose first operator is a unary `+` or `-`: `[R1-2+1]` has d = -2+1 = -1, `[R1-(2+1)]` has d = -3, `[R1+T*2]` has d = T*2 |
| 4 | `[e]` | EA = e (extension word). Any bracketed operand whose content does not start with a register |
| 5 | `[Rb]+` | EA = Rb, then Rb = Rb + 1 (post-increment) |
| 6 | `-[Rb]` | Rb = Rb - 1, then EA = Rb (pre-decrement) |
| 7 | `#e` quick | value is a number 0..7 held in the B field (7.3) |

For modes 2 to 6 the operand's value, when the instruction reads it, is the memory word at
EA. Register increments and decrements wrap. `[R1]` (mode 2) and `[R1+0]` (mode 3) are
different encodings. A bracketed operand that starts with a register followed by anything other
than `]`, `+` or `-` (e.g. `[R1*2]`) is BAD_OPERAND. An operand that fits none of the forms is
BAD_OPERAND (in particular a bare expression where the shape is not `tgt`, e.g. `MOV R1, 5`).

### 7.3 Quick immediates

An immediate `#e` is encoded in mode 7 (one word, value in the B field) when `e` is
literal-only (3.6) and its value, before reduction, is between 0 and 7. Otherwise it uses mode
1. So `#5`, `#2+3` and `#'\0'` are quick; `#K` (a symbol, even if K is 5), `#$` , `#-1`, `#8`
and `#65536` use mode 1. A bare-expression `tgt` always uses mode 1. The literal-only
expression of an immediate is evaluated in pass 1 (so `#1/0` is a pass-1 DIV_ZERO).

### 7.4 Encoding

Each instruction is one word, followed by one extension word when the instruction has a
`src`/`mem`/`tgt` operand in mode 1, 3 or 4:

    bits 15..10  opcode
    bits  9..7   A: the register Ra (0 if the instruction has no Ra)
    bits  6..4   B: the register Rb (modes 0, 2, 3, 5, 6), the quick value (mode 7), else 0
    bits  3..0   M: the mode (0 if the instruction has no src/mem/tgt operand)

The extension word holds the immediate value (mode 1), the displacement d (mode 3) or the
address (mode 4), reduced.

### 7.5 Instruction table

| opcode | mnemonic | operands | opcode | mnemonic | operands |
|---|---|---|---|---|---|
| 0x00 | HALT | — | 0x1D | JMP | tgt |
| 0x01 | NOP | — | 0x1E | CALL | tgt |
| 0x02 | MOV | Ra, src | 0x1F | RET | — |
| 0x03 | ST | Ra, mem | 0x20 | RETI | — |
| 0x04 | ADD | Ra, src | 0x21 | JZ (alias JEQ) | tgt |
| 0x05 | ADC | Ra, src | 0x22 | JNZ (alias JNE) | tgt |
| 0x06 | SUB | Ra, src | 0x23 | JC (alias JLTU) | tgt |
| 0x07 | SBC | Ra, src | 0x24 | JNC (alias JGEU) | tgt |
| 0x08 | CMP | Ra, src | 0x25 | JN | tgt |
| 0x09 | AND | Ra, src | 0x26 | JNN | tgt |
| 0x0A | OR | Ra, src | 0x27 | JV | tgt |
| 0x0B | XOR | Ra, src | 0x28 | JNV | tgt |
| 0x0C | TST | Ra, src | 0x29 | JLT | tgt |
| 0x0D | SHL | Ra, src | 0x2A | JGE | tgt |
| 0x0E | SHR | Ra, src | 0x2B | JLE | tgt |
| 0x0F | SAR | Ra, src | 0x2C | JGT | tgt |
| 0x10 | ROL | Ra, src | 0x2D | JLEU | tgt |
| 0x11 | ROR | Ra, src | 0x2E | JGTU | tgt |
| 0x12 | MUL | Ra, src | 0x2F | DJNZ | Ra, tgt |
| 0x13 | MULS | Ra, src | 0x30 | EI | — |
| 0x14 | DIVU | Ra, src | 0x31 | DI | — |
| 0x15 | MODU | Ra, src | 0x32 | IN | Ra |
| 0x16 | DIVS | Ra, src | 0x33 | PUTC | src |
| 0x17 | MODS | Ra, src | 0x34 | PUTN | src |
| 0x18 | NEG | Ra, src | 0x35 | SETT | src |
| 0x19 | NOT | Ra, src | 0x36 | GETF | Ra |
| 0x1A | LEA | Ra, mem | 0x37 | SETF | src |
| 0x1B | PUSH | src | 0x38 | SWAP | Ra, src |
| 0x1C | POP | Ra | | | |

Opcodes 0x39 to 0x3F are illegal (13.4). The wrong number of operands, or an operand of the
wrong shape (e.g. `ST R1, R2`, `ST R1, #5`, `LEA R1, R2`, a non-register where `Ra` is
required), is BAD_OPERAND.

---------------------------------------------------------------------------------------

## 8. The two passes and assembly errors

**Pass 1** reads the source from top to bottom: it collects macro definitions, expands
invocations, applies conditional assembly, defines symbols, assigns every statement its
address, evaluates pass-1 expressions (`.org`, `.fill` counts, `.align`, `.equ`, `.if`, and the
literal-only expressions of immediates), and parses every operand and expression completely.
So syntax errors, operand-shape errors, unknown mnemonics, duplicate symbols, macro and
conditional errors are all pass-1 errors, as are errors in evaluating pass-1 expressions.

**Pass 2** goes over the statements of the expanded source in order and evaluates every other
expression (instruction extension words, `.word` and `.fill` values, `.entry`), producing the
memory image. A symbol that is not defined anywhere is UNDEFINED_SYMBOL; division by zero is
DIV_ZERO.

If assembly fails, the program does not run. Only one error is reported: the first error pass
1 meets; if pass 1 meets none, the first error pass 2 meets. Error kinds:

`SYNTAX`, `UNKNOWN_MNEMONIC`, `BAD_OPERAND`, `UNDEFINED_SYMBOL`, `NOT_YET_DEFINED`,
`DUPLICATE_SYMBOL`, `DIV_ZERO`, `MACRO`, `COND`.

The line number reported is the original source line of the statement (5.3 for macro
expansions).

**The image.** The memory image is all 65536 words after pass 2: the emitted words at their
addresses, every other word 0.

---------------------------------------------------------------------------------------

## 9. Machine state at start

9.1 Memory holds the image. 9.2 R0..R7 are 0 (so the first PUSH writes address 0xFFFF).
9.3 PC is the entry address. 9.4 C = Z = N = V = IE = 0. 9.5 The cache is empty (all lines
invalid), the timer is off (period 0) with no interrupt pending, the cycle count and the
instruction count are 0, and there is no pending load (12.4).

9.6 **Input queue.** If `NAME.in` exists it holds whitespace-separated decimal integers
(possibly negative); each is reduced and queued in order. Otherwise the queue is empty.

**FLAGS word.** Where the flags are read or written as a word (GETF, SETF, interrupt entry,
RETI): bit 0 = C, bit 1 = Z, bit 2 = N, bit 3 = V, bit 4 = IE, other bits 0.

---------------------------------------------------------------------------------------

## 10. The execution loop

Repeat:

1. If the instruction count has reached 500,000, stop with status `LIMIT`.
2. If a timer interrupt is pending and IE = 1: clear pending and perform an **interrupt entry**
   through vector 0x0001 (13.2), pushing the current PC. Add its cycles, clear the pending load
   (12.4), then do the **timer update** (13.1).
3. Fetch the word at PC and decode it. If the opcode is illegal, or the instruction has a
   src/mem/tgt operand and M is 8..15, or the operand shape is `mem` and M is 0, 1 or 7: stop
   with status `ILLEGAL` (PC still addresses that word; nothing else changes, no cycles).
   For instructions without a src/mem/tgt operand, the B and M fields are ignored, and
   likewise A for instructions without Ra.
4. The instruction's length is 2 if it has a src/mem/tgt operand and M is 1, 3 or 4, else 1.
   The extension word is read now (from address PC+1). Set PC to the address after the
   instruction.
5. Execute it (section 11), computing its cycle cost (section 12).
6. Add the cost to the cycle count and 1 to the instruction count.
7. If it was HALT, stop with status `HALT`.
8. If it was SETT with a non-zero period, set the next fire time (13.1).
9. Do the timer update (13.1).

Instruction fetch reads memory directly (not through the cache) and sees the current memory,
so a program can modify its own code. An extension word is read at step 4, before execution.

---------------------------------------------------------------------------------------

## 11. Instruction semantics

### 11.1 Order of work inside one instruction

1. Read Ra's value (call it `a`) if the instruction uses Ra as an input (`ST`, the ALU
   operations, `DJNZ`).
2. Evaluate the operand: compute EA (applying the post-increment or pre-decrement to Rb), and
   then, if the instruction reads its operand value (every instruction with an operand except
   `ST` and `LEA`), read it (from memory for modes 2 to 6). Call the value `v`.
3. Compute, then write the result to Ra. A result written to Ra replaces any increment just
   applied to the same register: `MOV R2, [R2]+` leaves R2 = the loaded word.

Below, `s(x)` is the signed reading of a word (x - 65536 if x >= 0x8000), and "ZN from r" means
Z = 1 if r = 0 else 0, N = bit 15 of r. Flags not mentioned are unchanged.

### 11.2 Moves and memory

* `MOV Ra, src`: Ra = v. ZN from v.
* `ST Ra, mem`: memory[EA] = a. No flags. (`a` was read before the operand's side effects, so
  `ST R2, [R2]+` stores the old R2.)
* `LEA Ra, mem`: Ra = EA (side effects applied, no memory read). No flags.
* `SWAP Ra, src`: Ra = ((v & 0xFF) << 8) | (v >> 8). ZN from the result.
* `PUSH src`: evaluate v, then SP = SP - 1, memory[SP] = v. (`PUSH SP` pushes the old SP.)
* `POP Ra`: read memory[SP], SP = SP + 1, then Ra = the word read. No flags. (`POP SP` thus
  leaves SP = the word read.)

### 11.3 Arithmetic

* `ADD Ra, src`: r = a + v. C = 1 if r > 0xFFFF. V = 1 if s(a) + s(v) is outside -32768..32767.
  Ra = r reduced. ZN from Ra.
* `ADC Ra, src`: like ADD with r = a + v + C and V tested on s(a) + s(v) + C.
* `SUB Ra, src`: r = a - v. C = 1 if r < 0 (a borrow). V = 1 if s(a) - s(v) is outside the
  signed range. Ra = r reduced. ZN from Ra.
* `SBC Ra, src`: like SUB with r = a - v - C, C = 1 if r < 0, V tested on s(a) - s(v) - C.
* `CMP Ra, src`: like SUB but Ra is not written.
* `NEG Ra, src`: like SUB computing 0 - v (with a = 0), result to Ra.
* `MUL Ra, src`: p = a * v (unsigned). Ra = p reduced. C = V = 1 if p > 0xFFFF. ZN from Ra.
* `MULS Ra, src`: p = s(a) * s(v). Ra = p reduced. C = V = 1 if p is outside -32768..32767.
  ZN from Ra.
* `DIVU Ra, src`: if v = 0, divide fault (13.3). Else Ra = a // v (unsigned). C = 0, V = 0, ZN.
* `MODU Ra, src`: if v = 0, divide fault. Else Ra = a mod v (unsigned). C = 0, V = 0, ZN.
* `DIVS Ra, src`: if v = 0, divide fault. Else q = s(a) / s(v) truncated toward zero. If q =
  32768 (only -32768 / -1) then Ra = 0x8000 and V = 1; else Ra = q reduced and V = 0. C = 0. ZN.
* `MODS Ra, src`: if v = 0, divide fault. Else Ra = (s(a) - s(v)*q) reduced, with q as in
  DIVS (the remainder takes the sign of the dividend; -32768 MODS -1 is 0). C = 0, V = 0, ZN.

### 11.4 Logic

* `AND`, `OR`, `XOR Ra, src`: Ra = a op v. ZN from Ra; C = 0, V = 0.
* `TST Ra, src`: like AND but Ra is not written.
* `NOT Ra, src`: Ra = ~v (reduced). ZN; C = 0, V = 0.

### 11.5 Shifts and rotates

The count is c = v & 15. If c = 0: Ra is unchanged, ZN from Ra, V = 0, C unchanged.
Otherwise (bit positions numbered 0 = least significant):

* `SHL`: r = (a << c) reduced; C = bit (16 - c) of a.
* `SHR`: r = a >> c (zeros in); C = bit (c - 1) of a.
* `SAR`: r = s(a) >> c (sign copies in), reduced; C = bit (c - 1) of a.
* `ROL`: r = rotate a left by c; C = bit 0 of r.
* `ROR`: r = rotate a right by c; C = bit 15 of r.

Then Ra = r, ZN from r, V = 0.

### 11.6 Control transfer

The target of `JMP`, `CALL`, the conditional jumps and `DJNZ` is the operand value v (so
`JMP R3` jumps to the address in R3, and `JMP [T+2]` jumps to the address stored at T+2).
The operand is always fully evaluated, including memory reads and increments, whether or not
the jump is taken.

* `JMP tgt`: PC = v.
* `CALL tgt`: push the return address (the address after the CALL instruction, as in 11.2's
  PUSH), then PC = v.
* `RET`: pop a word (as POP does) into PC.
* `RETI`: pop the FLAGS word (all five flags, including IE, are set from it), then pop PC.
* `DJNZ Ra, tgt`: Ra = a - 1 (reduced); if the new Ra is not 0, PC = v. No flags.
* Conditional jumps (PC = v if the condition holds):

| mnemonic | condition | mnemonic | condition |
|---|---|---|---|
| JZ | Z = 1 | JNZ | Z = 0 |
| JC | C = 1 | JNC | C = 0 |
| JN | N = 1 | JNN | N = 0 |
| JV | V = 1 | JNV | V = 0 |
| JLT | N ≠ V | JGE | N = V |
| JLE | Z = 1 or N ≠ V | JGT | Z = 0 and N = V |
| JLEU | C = 1 or Z = 1 | JGTU | C = 0 and Z = 0 |

### 11.7 Other

* `HALT`: stop (10.7). `NOP`: nothing.
* `EI`: IE = 1. `DI`: IE = 0.
* `IN Ra`: if the input queue is non-empty, take its first word into Ra and set C = 0;
  otherwise Ra = 0xFFFF and C = 1. ZN from Ra. V unchanged.
* `PUTC src`: append one byte, v & 0xFF, to the output.
* `PUTN src`: append the decimal text of s(v) in ASCII (`-5`, `0`, `32767`), no separator.
* `SETT src`: set the timer period to v and clear any pending timer interrupt (13.1).
* `GETF Ra`: Ra = the FLAGS word. `SETF src`: all five flags from v (bits as in 9.6).

---------------------------------------------------------------------------------------

## 12. Cycle costs

The cost of one executed instruction is the sum of:

### 12.1 Fetch

1 cycle per word of the instruction (1 or 2).

### 12.2 Base

| instructions | base |
|---|---|
| MUL, MULS | 4 |
| DIVU, MODU, DIVS, MODS | 10 (also when they fault) |
| every other instruction, HALT included | 1 |

### 12.3 Data memory accesses (the cache)

Every data read or write goes through a direct-mapped cache of 8 lines, each holding 4
consecutive words (the block of addresses with the same `addr >> 2`). For an address:
line index = `(addr >> 2) & 7`, tag = `addr >> 5`.

* **Read**: a hit (that line is valid and holds this tag) costs 1. A miss costs 5 and fills the
  line with this tag (whatever it held is discarded).
* **Write**: memory is always updated (write-through). A hit costs 1 (the line stays valid; it
  now holds the new word). A miss costs 3 and does **not** change the cache.

Data accesses are: an operand read in modes 2 to 6 (every instruction with an operand except
ST and LEA), the ST write, and every push and pop (PUSH, POP, CALL, RET, RETI, interrupt and
fault entry). Instruction fetch never touches the cache. The cache is purely a cost model: a
read always returns the current memory word.

### 12.4 Load-use stall

An instruction **loads** register X if it is `MOV X, src` with src in mode 2 to 6, or
`POP X`. Nothing else loads (not IN, not RET, not the register increments of modes 5 and 6).

An instruction **reads** register X if:
* X is its Ra and it is ST, ADD, ADC, SUB, SBC, CMP, AND, OR, XOR, TST, SHL, SHR, SAR, ROL,
  ROR, MUL, MULS, DIVU, MODU, DIVS, MODS or DJNZ; or
* X is its Rb and it has a src/mem/tgt operand in mode 0, 2, 3, 5 or 6; or
* X is R7 and it is PUSH, POP, CALL, RET or RETI.

If the previously executed instruction loaded X and this instruction reads X, add 1 cycle.
"Previously executed" means immediately before with no interrupt or fault entry in between:
an entry clears the pending load.

### 12.5 Control transfer

* JMP, CALL: +1.
* RET, RETI: +2.
* Conditional jumps and DJNZ use static prediction: the jump is **predicted taken** if its
  target v is less than or equal to the address of the jump instruction itself, otherwise
  predicted not taken. Taken and predicted taken: +1. Taken and predicted not taken: +3. Not
  taken and predicted taken: +3. Not taken and predicted not taken: +0.

### 12.6 Example

`DJNZ R1, .loop` (2 words) jumping backward: 2 + 1 + 1 = 4 cycles; on the last pass, falling
through: 2 + 1 + 3 = 6. `MOV R1, [R2+4]` missing the cache: 2 + 1 + 5 = 8.

---------------------------------------------------------------------------------------

## 13. Timer, interrupts and faults

### 13.1 The timer

The timer has a period P (0 = off) and a next fire time F. `SETT` sets P = v and clears the
pending flag; then (step 10.8), if P > 0, F = (cycle count after the SETT) + P.

**Timer update** (steps 10.2 and 10.9): if P > 0, then while F <= the cycle count: set the
pending flag and F = F + P. (Several expiries before the interrupt is taken collapse into one
pending interrupt.) If P = 0 nothing happens.

### 13.2 Interrupt and fault entry

An entry through vector address X (0x0001 for the timer, 0x0002 for divide faults) with return
address RA does: push RA, push the FLAGS word (both pushes as in PUSH: SP decremented, word
written through the cache), set IE = 0, set PC = memory[X], and clear the pending load. It costs
4 cycles plus the costs of the two writes. There is no special case for a vector word of 0:
execution simply continues at address 0.

### 13.3 Divide faults

When DIVU, MODU, DIVS or MODS has v = 0, Ra and the flags are left unchanged and, at the end of
the instruction, a fault entry through vector 0x0002 happens with RA = the address after the
faulting instruction. The pushed FLAGS word is the flags as they were (IE included). The entry's
cost is added to the faulting instruction's cost (which still counts as one executed
instruction). The timer update of step 10.9 happens after.

### 13.4 Stopping

Execution stops with status HALT (a HALT executed), ILLEGAL (an undecodable word, 10.3) or
LIMIT (500,000 instructions executed, 10.1).

---------------------------------------------------------------------------------------

## 14. The answer line

For a program that assembles, the answer line is five fields separated by single spaces:

    STATUS CYCLES INSTRUCTIONS OUTCRC MEMCRC

* STATUS: `HALT`, `ILLEGAL` or `LIMIT`.
* CYCLES, INSTRUCTIONS: the final counts in decimal.
* OUTCRC: the CRC-32 of the output bytes, 8 lowercase hex digits.
* MEMCRC: the CRC-32 of the final memory (all 65536 words, address 0 first, each as two bytes,
  high byte first: 131072 bytes), 8 lowercase hex digits.

CRC-32 is the common one (polynomial 0x04C11DB7 reflected, initial value 0xFFFFFFFF, final
xor 0xFFFFFFFF), as computed by Python's `zlib.crc32` or `binascii.crc32`. The CRC-32 of no
bytes is `00000000`.

For a program that fails to assemble, the answer line is `ERROR LINE KIND`, e.g.
`ERROR 17 UNDEFINED_SYMBOL`.

---------------------------------------------------------------------------------------

## 15. The examples folder

`data/examples/` holds worked programs. For each example `E`:

* `E.kas` (and `E.in` when it has an input queue): the program.
* `E.report`: the answer line and, for programs that assemble, the final state:
  status, PC, cycle and instruction counts, registers, flags, entry address, and the output text.
* `E.lst` (programs that assemble): the listing. One line per statement that emits words (a
  statement with more than 4 words continues on further lines, 4 words per line):
  `ADDR: WORDS | LINE | source text` (WORDS left-aligned in 19 columns, LINE right-aligned in 4;
  for statements from a macro expansion the text is the invocation line), addresses and words in
  4-digit lowercase hex.
* `E.trace` (some examples): one line per executed instruction,
  `COUNT PC WORD MNEMONIC +COST =TOTAL` (COUNT = instruction count after it, PC and WORD in hex,
  TOTAL = cycle count after it), and one line `INT RA +COST =TOTAL` per interrupt entry
  (RA = the pushed return address; a fault entry is included in its instruction's cost).
