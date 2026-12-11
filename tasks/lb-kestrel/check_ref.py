"""Independent checks of the KESTREL reference: hand-computed cycle counts for tiny programs,
and program outputs recomputed in plain Python. Run: python -I check_ref.py"""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

def cycles(body, q=""):
    ans, det = S.run_program("        .org 0x0100\n" + body, q)
    return det["machine"].cycles, det["machine"]

CASES = [
    # (program body, expected cycles computed by hand from SPEC sections 12.1-12.5)
    ("        MOV R1, [0x0200]\n        ADD R1, R1\n        HALT\n", 8 + 3 + 2),      # load-use stall
    ("        MOV R1, [0x0200]\n        ADD R2, R2\n        HALT\n", 8 + 2 + 2),      # no stall
    ("        PUSH #5\n        POP R1\n        PUSH R1\n        HALT\n", 5 + 7 + 4 + 2),  # #5 is quick; POP->PUSH stall, write hit
    ("        CMP R0, R0\n        JZ fwd\n        NOP\nfwd:    HALT\n", 2 + 6 + 2),     # forward taken: +3
    ("        MOV R1, [0x0300]\n        ST R1, [0x0301]\n        ST R1, [0x0304]\n        MOV R2, [0x0304]\n        HALT\n",
     8 + 5 + 6 + 8 + 2),                                    # ST reads R1 right after its load: stall; write hit/miss, no allocate
    ("        MOV R1, [0x0000]\n        MOV R1, [0x0020]\n        MOV R1, [0x0000]\n        HALT\n", 8 + 8 + 8 + 2),  # conflict
    ("        MOV R1, #3\nback:   DJNZ R1, back\n        HALT\n", 2 + 4 + 4 + 6 + 2),      # #3 quick; backward predicted taken
    ("        MOV R1, #7\n        MUL R1, R1\n        DIVU R1, #7\n        HALT\n", 2 + 5 + 11 + 2),
    ("        CALL f\n        HALT\nf:      RET\n", (2 + 1 + 3 + 1) + 2 + (1 + 1 + 5 + 2)),  # CALL write miss, RET read miss
]

def main():
    bad = 0
    for body, want in CASES:
        got, _ = cycles(body)
        flag = "ok " if got == want else "BAD"
        bad += got != want
        print(flag, want, got, body.strip().replace("\n", " | "))
    # timer: SETT #30 (3, T=3, F=33), EI (2, T=5), 14 NOPs (T=33 -> pending, F=63),
    # entry 4+3+3 (T=43), PUTC #'i' 3 (T=46), RETI 2+5+1+2 (T=56), HALT 2 (T=58)
    got, m = cycles("        .org 0x0001\n        .word h\n        .org 0x0100\n        SETT #30\n        EI\n"
                    + "        NOP\n" * 14 + "        HALT\nh:      PUTC #'i'\n        RETI\n")
    ok = got == 58 and bytes(m.out) == b"i"
    print("ok " if ok else "BAD", "timer program 58", got, bytes(m.out))
    bad += not ok
    # outputs recomputed in Python
    d = os.path.join(HERE, "data", "inputs")
    def s16(v):
        v &= 0xFFFF
        return v - 65536 if v & 0x8000 else v
    q = [int(t) for t in open(os.path.join(d, "p01_sum.in")).read().split()]
    want = f"{len(q)} {s16(sum(q))} {min(q)} {max(q)}\n".encode()
    _, det = S.run_program(open(os.path.join(d, "p01_sum.kas")).read(), open(os.path.join(d, "p01_sum.in")).read())
    print("p01 output", "ok " if bytes(det["machine"].out) == want else "BAD")
    bad += bytes(det["machine"].out) != want
    q = sorted(s16(int(t)) for t in open(os.path.join(d, "p05_sort.in")).read().split())
    ck = 0
    for v in q:
        ck = (ck * 31 + (v & 0xFFFF)) & 0xFFFF
    want = (" ".join(map(str, q)) + " \n" + str(s16(ck)) + "\n").encode()
    _, det = S.run_program(open(os.path.join(d, "p05_sort.kas")).read(), open(os.path.join(d, "p05_sort.in")).read())
    print("p05 output", "ok " if bytes(det["machine"].out) == want else "BAD")
    bad += bytes(det["machine"].out) != want
    crc = 0xFFFF
    for b in b"The quick brown fox jumps over the lazy dog. 0123456789":
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    want = (f"{crc:04x}\n" * 2).encode()
    _, det = S.run_program(open(os.path.join(d, "p07_crc16.kas")).read())
    print("p07 output", "ok " if bytes(det["machine"].out) == want else "BAD")
    bad += bytes(det["machine"].out) != want
    from math import comb, factorial
    want = "".join(f"{s16(x)}\n" for x in [comb(5, 2), comb(12, 5), factorial(7), comb(10, 10), factorial(8),
                                           comb(16, 3), factorial(9)]).encode()
    _, det = S.run_program(open(os.path.join(d, "p06_recurse.kas")).read())
    print("p06 output", "ok " if bytes(det["machine"].out) == want else "BAD")
    bad += bytes(det["machine"].out) != want
    # p08, worked by hand from the source: BIG = 65538 stored as 2; NEG1 stores 65535 so the .else
    # branch runs (222); invocation numbers 4, 15 and 23 (0-based, outer before inner); dbl 3+1
    # substitutes text, so #3+1*2 = 5; hi+lo of 0x1234 = 70; table+2 was overwritten with 33;
    # "DJNZ R5, 1b" reaches the 1: inside skipnext, so 'b' once and 'a' three times; the squares
    # 0+1+4+9+16+25 = 55; counting instruction words (quick immediates one word) puts sq at 386,
    # fillz at 392 (.align 8 leaves it), str at 395 ('A' at str+1 = 65), and the `show #$` at 369.
    want = b"5 5 2\n222 4;5 70\n33 33 10;20;33;40;\nbaaa\n3,2,1,15;55\n392 392 65 369\n2,1,23;"
    _, det = S.run_program(open(os.path.join(d, "p08_macros.kas")).read())
    print("p08 output", "ok " if bytes(det["machine"].out) == want else "BAD")
    bad += bytes(det["machine"].out) != want
    print("FAILURES:", bad)

main()
