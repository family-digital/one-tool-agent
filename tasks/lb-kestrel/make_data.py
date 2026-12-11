"""Writes data/ for lb-kestrel from scratch: SPEC.md, examples/, inputs/.

Deterministic: the only randomness (input queues) uses fixed seeds.
The examples' expected outputs come from solution.py (verified separately: check_ref.py, check_emu.py).
"""
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

HEX4 = """
; hex4: print R4 as four hex digits (R4 is unchanged; R5 is clobbered)
hex4:   PUSH R6
        MOV R6, #4
.dig:   ROL R4, #4
        MOV R5, R4
        AND R5, #15
        PUTC [R5+digits]
        DJNZ R6, .dig
        POP R6
        RET
digits: .ascii "0123456789abcdef"
"""

EXAMPLES = {}
INPUTS = {}
QUEUES = {}

# ------------------------------------------------------------------ examples

EXAMPLES["ex1_countdown"] = """; Count down from each queued number, print the running total.
        .org 0x0100
start:  MOV R6, #0          ; total
next:   IN R1
        JC done
        PUTN R1
        PUTC #':'
.loop:  ADD R6, R1
        DJNZ R1, .loop
        PUTN R6
        PUTC #10
        JMP next
done:   PUTC #'#'
        HALT
"""
QUEUES["ex1_countdown"] = "3 5\n1\n"

EXAMPLES["ex2_banner"] = """; Macros, strings and data directives.
        .org 0x0100
.equ WIDTH, 12

.macro line ch, n=WIDTH
        MOV R1, #\\n
        MOV R2, #\\ch
1:      PUTC R2
        DJNZ R1, 1b
        PUTC #10
.endm

.macro say text
        MOV R1, #msg\\@
        CALL puts
        JMP after\\@
msg\\@:  .asciz "\\text\\n"
after\\@:
.endm

main:   line '='
        say Hello
        say <KESTREL-16>
        line '-', 5
        MOV R3, [count]
        PUTN R3
        PUTC #10
        HALT

puts:   MOV R0, [R1]+
        JZ .done
        PUTC R0
        JMP puts
.done:  RET

        .align 8
count:  .word lo(0x1234) + hi(0x1234), $
        .pstr "ab"
        .fill 3, $
"""

EXAMPLES["ex3_tick"] = """; A timer interrupt every 40 cycles while the main loop runs.
        .org 0x0001
        .word tick
        .org 0x0100
main:   MOV R0, #0
        SETT #40
        EI
        MOV R1, #12
.loop:  ADD R0, R1
        MOV R2, [0x0200]
        DJNZ R1, .loop
        DI
        PUTN R0
        PUTC #10
        HALT

tick:   PUTC #'*'
        RETI
"""

EXAMPLES["ex4_broken"] = """; This program does not assemble.
        .org 0x0100
.macro store reg, where
        ST \\reg, \\where
.endm
main:   MOV R1, #0x0300
        store R1, [0x0300]
        store R1, R2
        HALT
"""

# ------------------------------------------------------------------ inputs

INPUTS["p01_sum"] = """; Count, sum, minimum and maximum (signed) of the input queue.
        .entry start
        .org 0x0100
start:  MOV R0, #0          ; sum
        MOV R1, #0          ; count
        MOV R2, #0x7FFF     ; minimum so far
        MOV R3, #0x8000     ; maximum so far
.next:  IN R4
        JC .done
        ADD R0, R4
        ADD R1, #1
        CMP R4, R2
        JGE .nomin
        MOV R2, R4
.nomin: CMP R4, R3
        JLE .nomax
        MOV R3, R4
.nomax: JMP .next
.done:  PUTN R1
        PUTC #' '
        PUTN R0
        PUTC #32
        PUTN R2
        PUTC #32
        PUTN R3
        PUTC #10
        HALT
"""
_r = random.Random(101)
QUEUES["p01_sum"] = " ".join(str(_r.randint(-30000, 30000)) for _ in range(23)) + "\n"

INPUTS["p02_strings"] = """; Print strings with subroutines and count vowels.
        .org 0x0100
main:   MOV R1, #greet
        CALL puts
        MOV R1, #msg2
        CALL puts
        MOV R1, #pmsg
        CALL putp
        MOV R1, #msg2       ; count the vowels in msg2
        MOV R2, #0
.loop:  MOV R3, [R1]+
        JZ .end
        MOV R4, #vowels
.scan:  MOV R5, [R4]+
        JZ .loop
        CMP R3, R5
        JNE .scan
        ADD R2, #1
        JMP .loop
.end:   PUTN R2
        PUTC #10
        HALT

; puts: print the zero-terminated string at R1
puts:   MOV R0, [R1]+
        JZ .done
        PUTC R0
        JMP puts
.done:  RET

; putp: print the length-prefixed string at R1, then a newline
putp:   MOV R2, [R1]+
        JZ .nl
.ch:    PUTC [R1]+
        DJNZ R2, .ch
.nl:    PUTC #'\\n'
        RET

greet:  .asciz "Hello, \\"KESTREL\\"!\\n"
msg2:   .asciz "tab\\there; a semicolon inside a string\\n"
pmsg:   .pstr "pascal\\x21"
vowels: .asciz "aeiouAEIOU"
"""

INPUTS["p03_bignum"] = """; 32-bit Fibonacci numbers in hex (ADD/ADC), a 32-bit SBC, and signed/unsigned compares.
        .org 0x0100
        .entry main
.equ COUNT, 40
main:   MOV R0, #0          ; a (low)
        MOV R1, #0          ; a (high)
        MOV R2, #1          ; b (low)
        MOV R3, #0          ; b (high)
        MOV R6, #COUNT
.loop:  MOV R4, R1
        CALL hex4
        MOV R4, R0
        CALL hex4
        PUTC #' '
        MOV R4, R2          ; (a, b) = (b, a + b)
        MOV R5, R3
        ADD R2, R0
        ADC R3, R1
        MOV R0, R4
        MOV R1, R5
        DJNZ R6, .loop
        PUTC #10
        SUB R2, R0          ; b - a, 32 bits
        SBC R3, R1
        MOV R4, R3
        CALL hex4
        MOV R4, R2
        CALL hex4
        PUTC #10
        MOV R1, #pairs
        MOV R6, #(pend-pairs)/2
.cmp:   MOV R2, [R1]+
        MOV R3, [R1]+
        CMP R2, R3
        JLT .lt
        JGT .gt
        PUTC #'='
        JMP .u
.lt:    PUTC #'<'
        JMP .u
.gt:    PUTC #'>'
.u:     CMP R2, R3
        JLTU .ult
        JGTU .ugt
        PUTC #'='
        JMP .nx
.ult:   PUTC #'<'
        JMP .nx
.ugt:   PUTC #'>'
.nx:    PUTC #' '
        DJNZ R6, .cmp
        PUTC #10
        HALT

pairs:  .word 1, 2, 0xFFFF, 1, 0x8000, 0x7FFF, 5, 5, -3, -4, 0, 0x8000, 0x7FFF, 0x8000
pend:
""" + HEX4

INPUTS["p04_flags"] = """; Flags table: each test prints the result (signed) and the FLAGS word.
        .org 0x0100
.macro T op, x, y
        MOV R1, #\\x
        MOV R2, #\\y
        SETF #0
        \\op R1, R2
        GETF R3
        CALL show
.endm
.macro TC op, x, y          ; the same with C = 1 before the operation
        MOV R1, #\\x
        MOV R2, #\\y
        SETF #1
        \\op R1, R2
        GETF R3
        CALL show
.endm
main:   T ADD, 0x7FFF, 1
        T ADD, 0xFFFF, 1
        T ADD, 0x8000, 0x8000
        TC ADC, 0xFFFF, 0
        TC ADC, 0x7FFE, 1
        T SUB, 0, 1
        T SUB, 0x8000, 1
        TC SBC, 5, 5
        TC SBC, 0, 0xFFFF
        T NEG, 0, 0x8000
        T NEG, 0, 0
        T SHL, 0x8001, 1
        TC SHL, 0x1234, 0
        TC SHL, 0x1234, 16
        T SHL, 0x0001, 17
        T SHR, 0x8001, 1
        T SAR, 0x8001, 15
        T SAR, 0x4000, 14
        T ROL, 0x8001, 1
        T ROR, 0x8001, 1
        TC ROR, 0x0002, 0
        T ROL, 0x1234, 12
        T MUL, 300, 300
        T MUL, 255, 257
        T MULS, -200, 200
        T MULS, -128, 256
        T DIVS, -32768, -1
        T DIVS, -7, 2
        T MODS, -7, 2
        T MODS, 7, -2
        T DIVU, 0xFFFF, 0x10
        T MODU, 0xFFFF, 0x10
        T MODS, -32768, -1
        T AND, 0xF0F0, 0x0FF0
        TC OR, 0, 0
        T XOR, 0xFFFF, 0x8000
        T NOT, 0, 0xFFFF
        T SWAP, 0, 0x12F0
        T CMP, 3, 5
        T TST, 0x00FF, 0xFF00
        TC SHR, 3, 2
        TC SAR, 0xFFFF, 16
        HALT

show:   PUTN R1
        PUTC #':'
        PUTN R3
        PUTC #10
        RET
"""

INPUTS["p05_sort"] = """; Read numbers into an array, insertion-sort them (signed), print them and a checksum.
        .org 0x0100
.equ ARR, 0x2000
main:   MOV R1, #ARR
        MOV R6, #0          ; count
.rd:    IN R0
        JC .sort
        ST R0, [R1]+
        ADD R6, #1
        JMP .rd
.sort:  MOV R2, #1          ; i
.outer: CMP R2, R6
        JGE .print
        MOV R0, [R2+ARR]    ; key = a[i]
        MOV R3, R2          ; j = i
.inner: TST R3, R3
        JZ .place
        MOV R4, [R3+ARR-1]  ; a[j-1]
        CMP R4, R0
        JLE .place
        ST R4, [R3+ARR]
        SUB R3, #1
        JMP .inner
.place: ST R0, [R3+ARR]
        ADD R2, #1
        JMP .outer
.print: MOV R1, #ARR
        MOV R5, R6
        MOV R3, #0          ; checksum
1:      MOV R0, [R1]+
        PUTN R0
        PUTC #' '
        MUL R3, #31
        ADD R3, R0
        DJNZ R5, 1b
        PUTC #10
        PUTN R3
        PUTC #10
        HALT
"""
_r = random.Random(505)
QUEUES["p05_sort"] = "\n".join(str(_r.randint(-2000, 30000)) for _ in range(52)) + "\n"

INPUTS["p06_recurse"] = """; Recursive binomial coefficients with a frame pointer, called through a table.
        .org 0x0100
main:   MOV R1, #jobs
.next:  MOV R2, [R1]+       ; n (-1 ends the table)
        CMP R2, #-1
        JEQ .end
        MOV R3, [R1]+       ; k
        PUSH R1
        PUSH R2
        PUSH R3
        CALL [R1]           ; the function named in the table
        ADD SP, #2          ; drop the arguments
        POP R1
        ADD R1, #1
        PUTN R0
        PUTC #10
        JMP .next
.end:   HALT

; binom(n, k), result in R0. After the prologue: [R6+3] = n, [R6+2] = k.
binom:  PUSH R6
        MOV R6, SP
        PUSH R4
        MOV R4, [R6+3]
        MOV R5, [R6+2]
        TST R5, R5
        JZ .one
        CMP R5, R4
        JEQ .one
        SUB R4, #1          ; binom(n-1, k-1)
        PUSH R4
        SUB R5, #1
        PUSH R5
        CALL binom
        ADD SP, #2
        PUSH R0             ; keep the partial result
        MOV R4, [R6+3]      ; binom(n-1, k)
        SUB R4, #1
        PUSH R4
        PUSH [R6+2]
        CALL binom
        ADD SP, #2
        POP R4
        ADD R0, R4
        JMP .out
.one:   MOV R0, #1
.out:   POP R4
        POP R6
        RET

; fact(n), iterative, same calling convention (k is ignored)
fact:   MOV R0, [SP+2]
        MOV R5, R0
1:      SUB R5, #1
        JLE 1f
        MUL R0, R5
        JMP 1b
1:      RET

jobs:   .word 5, 2, binom
        .word 12, 5, binom
        .word 7, 0, fact
        .word 10, 10, binom
        .word 8, 0, fact
        .word 16, 3, binom
        .word 9, 0, fact
        .word -1
"""

INPUTS["p07_crc16"] = """; CRC-16 (poly 0x1021, initial 0xFFFF) of a message: bitwise, then with a table.
        .org 0x0100
.equ POLY, 0x1021
main:   MOV R0, #0xFFFF
        MOV R1, #msg
.byte:  MOV R2, [R1]+
        JZ .done
        SHL R2, #8
        XOR R0, R2
        MOV R3, #8
.bit:   SHL R0, #1
        JNC .nox
        XOR R0, #POLY
.nox:   DJNZ R3, .bit
        JMP .byte
.done:  MOV R4, R0
        CALL hex4
        PUTC #10
        MOV R1, #0          ; build the table
.tb:    MOV R0, R1
        SHL R0, #8
        MOV R3, #8
.tbit:  SHL R0, #1
        JNC 1f
        XOR R0, #POLY
1:      DJNZ R3, .tbit
        ST R0, [R1+table]
        ADD R1, #1
        CMP R1, #256
        JNE .tb
        MOV R0, #0xFFFF     ; table-driven pass
        MOV R1, #msg
.tbyte: MOV R2, [R1]+
        JZ .tdone
        MOV R3, R0
        SHR R3, #8
        XOR R3, R2
        SHL R0, #8
        XOR R0, [R3+table]
        JMP .tbyte
.tdone: MOV R4, R0
        CALL hex4
        PUTC #10
        HALT

msg:    .asciz "The quick brown fox jumps over the lazy dog. 0123456789"
""" + HEX4 + """
        .align 64
table:  .fill 256, 0
"""

INPUTS["p08_macros"] = """; Assembler workout: most of what this prints was computed by the assembler.
        .org 0x0100
        .entry start
.equ K, 5
.equ NEG1, -1
.equ BIG, 0xFFFF + 3

.macro squares n
        .if \\n > 0
        squares \\n-1
        .word (\\n-1)*(\\n-1)
        .endif
.endm

.macro show val, sep=' '
        MOV R0, \\val
        PUTN R0
        PUTC #\\sep
.endm

.macro countdown reg, from=3
        MOV \\reg, #\\from
loop\\@: PUTN \\reg
        PUTC #','
        DJNZ \\reg, loop\\@
.endm

.macro twice body
        \\body
        \\body
.endm

.macro dbl x
        show #\\x*2
.endm

.macro tag
        show #\\@, ';'
.endm

.macro skipnext
        JMP 1f
        PUTC #'X'
1:
.endm

start:  show #K
        show #5
        show #BIG, '\\n'
        .if NEG1 < 0
        show #111
        .else
        show #222
        .endif
        JMP .fin
        PUTC #'?'
.fin:   tag
        dbl 3+1
        show #hi(0x1234)+lo(0x1234), '\\n'
        twice show [table+2]
        MOV R1, #table
        MOV R3, #tlen
1:      show [R1]+, ';'
        DJNZ R3, 1b
        PUTC #10
        MOV R5, #3
1:      PUTC #'b'
        skipnext
        PUTC #'a'
        DJNZ R5, 1b
        PUTC #10
        countdown R2
        tag
        JMP .fin
        PUTC #'?'
.fin:   MOV R1, #sq
        MOV R3, #0
        MOV R4, #sqend-sq
2:      ADD R3, [R1]+
        DJNZ R4, 2b
        show R3, '\\n'
        show [fillz+2]
        show #fillz
        show [str+1]
        show #$, '\\n'
        countdown R6, 2
        tag
        HALT

sq:     squares 6
sqend:
        .align 8
fillz:  .fill 3, $
str:    .pstr "\\x41BC"
        .org 0x0600
table:  .word 10, 20, 30, 40
        .equ tlen, $-table
        .org table+2
        .word 33
"""

INPUTS["p09_timer"] = """; Timer interrupts: the handler counts ticks and prints them; the main loop works between.
        .org 0x0001
        .word handler
        .org 0x0100
.equ TICKS, 0x0800
.equ WORK, 0x1000
main:   MOV R0, #0
        ST R0, [TICKS]
        SETT #300
        EI
        MOV R1, #0          ; progress
.outer: MOV R2, #WORK
        MOV R3, #12
.inner: MOV R4, [R2]
        ADD R4, R1
        ST R4, [R2]+
        ADD R2, #7
        DJNZ R3, .inner
        ADD R1, #1
        DI                  ; nothing interrupts the report
        PUTC #'.'
        PUTN R1
        MOV R5, #20
.spin:  DJNZ R5, .spin
        EI
        MOV R0, [TICKS]
        CMP R0, #9
        JLT .outer
        SETT #0
        PUTC #10
        PUTN R1
        HALT

handler: PUSH R0
        MOV R0, [TICKS]
        ADD R0, #1
        ST R0, [TICKS]
        PUTC #'t'
        PUTN R0
        CMP R0, #5
        JNE .x
        SETT #97            ; faster after the fifth tick
.x:     POP R0
        RETI
"""

INPUTS["p10_selfmod"] = """; Jump tables, self-modifying code, LEA side effects, and finally executing data.
        .org 0x0100
.equ ONE, 1
main:   MOV R1, #6
.loop:  MOV R2, R1
        AND R2, #3
        JMP [R2+jtab]
.c0:    PUTC #'A'
        JMP .next
.c1:    PUTC #'B'
.patch: MOV R3, #ONE        ; the extension word of this MOV is rewritten below
        PUTN R3
        ADD R3, #ONE
        ST R3, [.patch+1]
        JMP .next
.c2:    PUTC #'C'
.sm:    NOP                 ; becomes PUTC R5 after the first pass through .c3
        JMP .next
.c3:    PUTC #'D'
        MOV R5, #'!'
        MOV R4, #(0x33 << 10) | (5 << 4)
        ST R4, [.sm]
.next:  DJNZ R1, .loop
        PUTC #10
        MOV R2, #buf        ; LEA with side effects
        LEA R1, [R2]+
        LEA R3, -[R2]
        LEA R4, [R2+5]
        SUB R4, R1
        PUTN R4
        PUTC #' '
        SUB R3, R1
        PUTN R3
        PUTC #10
        MOV R1, #buf+4      ; pre-decrement reads
        MOV R0, -[R1]
        PUTN R0
        MOV R0, -[R1]
        PUTN R0
        PUSH -[R1]
        POP R0
        PUTN R0
        PUTC #10
        MOV R5, #3          ; DJNZ through a memory target
        MOV R6, #0
.d:     ADD R6, R5
        DJNZ R5, [dvec]
        PUTN R6
        PUTC #10
        MOV R3, #sub
        CALL R3
        JMP data

sub:    PUTC #'s'
        RET

dvec:   .word main.d
jtab:   .word main.c0, main.c1, main.c2, main.c3
buf:    .word 7, 8, 9, 10
data:   .word (0x33 << 10) | 7          ; PUTC #0 (quick form): appends a zero byte
        .word (0x34 << 10) | (6 << 4)   ; PUTN R6
        .word (0x02 << 10) | (1 << 7) | 1, 0x4142  ; MOV R1, #0x4142
        .word (0x38 << 10) | (2 << 7) | (1 << 4)   ; SWAP R2, R1
        .word (0x33 << 10) | (2 << 4)   ; PUTC R2
        .word (0x33 << 10) | (1 << 4)   ; PUTC R1
        .word 0xFC00                    ; opcode 0x3F: illegal
"""

INPUTS["p11_faults"] = """; Divide faults through a handler, flags across RETI, POP SP, and a vector overwritten by the stack.
        .org 0x0002
        .word dfault
        .org 0x0100
main:   MOV SP, #0x0F00
        EI
        MOV R1, #100
        MOV R2, #0
        SETF #0b10101       ; IE, N and C set
        DIVU R1, R2         ; faults; the handler sets R1 = -1
        GETF R3
        PUTN R1
        PUTC #' '
        PUTN R3
        PUTC #10
        MOV R1, #-7
        MOV R2, #0
        MODS R1, [zero]     ; faults again (operand from memory)
        PUTN R1
        PUTC #10
        MOV R0, SP          ; POP SP: SP takes the popped word
        MOV R4, #0x0E00
        PUSH R4
        POP SP
        MOV R5, SP
        SUB R5, R0
        PUTN R5
        PUTC #10
        MOV SP, R0
        PUSH SP             ; pushes the old SP
        POP R5
        SUB R5, R0
        PUTN R5
        PUTC #10
        MOV SP, #3          ; the next entry pushes over the vectors
        DIVU R1, #0         ; RA goes to 0x0002, FLAGS to 0x0001, then PC = memory[2] = RA
        PUTC #'r'
        MOV R0, [0x0001]
        PUTN R0
        PUTC #10
        JMP $               ; spin until the instruction limit

dfault: PUSH R0
        GETF R0             ; IE is 0 inside the handler
        PUTC #'F'
        PUTN R0
        PUTC #'@'
        MOV R0, [SP+2]      ; the return address
        SUB R0, #main
        PUTN R0
        PUTC #' '
        MOV R1, #-1
        POP R0
        RETI

zero:   .word 0
"""

INPUTS["p12_asmerr"] = """; A program with more than one problem.
        .org 0x0100
.equ LIMIT, 40

.macro reserve n
        .fill \\n, 0
.endm

.macro unused
        this is not valid at all
.endm

main:   MOV R1, #LIMIT
        MOV R2, #missing_label
.loop:  ADD R0, R1
        DJNZ R1, .loop
        .if LIMIT > 100
        utter nonsense here
        .else
        PUTN R0
        .endif
        HALT

        .org 0x0400
table:  .word 1, 2, 3
buf:    reserve bufsize
        .word table

.equ bufsize, 16
        HALT
"""


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    data = os.path.join(HERE, "data")
    if os.path.exists(data):
        shutil.rmtree(data)
    os.makedirs(os.path.join(data, "examples"))
    os.makedirs(os.path.join(data, "inputs"))
    with open(os.path.join(HERE, "spec.md"), encoding="utf-8") as f:
        write(os.path.join(data, "SPEC.md"), f.read())
    for name, src in EXAMPLES.items():
        q = QUEUES.get(name, "")
        write(os.path.join(data, "examples", name + ".kas"), src)
        if q:
            write(os.path.join(data, "examples", name + ".in"), q)
        trace = name in ("ex1_countdown", "ex3_tick")
        ans, det = S.run_program(src, q, trace=trace)
        write(os.path.join(data, "examples", name + ".report"), S.format_report(src, det))
        if det.get("listing") is not None:
            write(os.path.join(data, "examples", name + ".lst"), S.format_listing(src, det["listing"]))
        if trace:
            write(os.path.join(data, "examples", name + ".trace"), "\n".join(det["machine"].trace) + "\n")
    for name, src in INPUTS.items():
        write(os.path.join(data, "inputs", name + ".kas"), src)
        if name in QUEUES:
            write(os.path.join(data, "inputs", name + ".in"), QUEUES[name])


if __name__ == "__main__":
    main()
