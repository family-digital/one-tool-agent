"""Reference solution for cr-vm-reverse.

Disassembly (recursive descent from the entry point; junk bytes sit behind
unconditional jumps/returns) shows the program reads N and computes

    sum over k = 1..N, over divisors d of k:  d^2 * T[(k/d + 3) % 7]   (mod p)

with p = 0x3B9AC000 | 0xA07 and a 7-entry table built at 0x400 before the
main loop. That is sum over d*e <= N of d^2 * w(e), w periodic with period 7,
which is evaluated in O(sqrt N) by grouping the values of N // e.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import importlib.util
import math
import sys

spec = importlib.util.spec_from_file_location("vm", "data/vm.py")
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)
image = open("data/prog.bin", "rb").read()

# ---- disassembler, used to read the program (kept for the record)
NAMES = {0x3A: "HALT", 0x91: "PUSH", 0x4C: "LOAD", 0x27: "STORE", 0x6E: "LOADI", 0x05: "STOREI",
         0xB2: "ADD", 0x1D: "SUB", 0xE8: "MUL", 0x73: "DIV", 0xC4: "MOD", 0x0F: "AND", 0xA1: "OR",
         0x9B: "XOR", 0x36: "SHL", 0x62: "SHR", 0x4A: "LT", 0xBE: "EQ", 0x58: "NEG", 0xD7: "DUP",
         0x84: "SWAP", 0x2E: "DROP", 0xF3: "OVER", 0x19: "ROT", 0x70: "JMP", 0x8D: "JZ", 0xC9: "JNZ",
         0x11: "CALL", 0x6B: "RET", 0xA9: "IN", 0x55: "OUT", 0xEE: "NOP"}


def disassemble(img):
    entry = int.from_bytes(img[4:6], "little")
    code_len = int.from_bytes(img[6:8], "little")
    n_init = int.from_bytes(img[8:10], "little")
    code = img[10 + 10 * n_init:10 + 10 * n_init + code_len]
    seen, todo, out = set(), [entry], {}
    while todo:
        pc = todo.pop()
        while pc not in seen and pc < len(code):
            seen.add(pc)
            op = NAMES[code[pc]]
            nxt = pc + 1
            arg = None
            if op == "PUSH":
                n = shift = 0
                while True:
                    b = code[nxt]
                    nxt += 1
                    n |= (b & 0x7F) << shift
                    shift += 7
                    if not b & 0x80:
                        break
                arg = (n >> 1) ^ -(n & 1)
            elif op in ("LOAD", "STORE", "CALL"):
                arg = int.from_bytes(code[nxt:nxt + 2], "little")
                nxt += 2
            elif op in ("JMP", "JZ", "JNZ"):
                arg = int.from_bytes(code[nxt:nxt + 2], "little", signed=True) + nxt + 2
                nxt += 2
            out[pc] = (op, arg)
            if op in ("JMP", "JZ", "JNZ", "CALL"):
                todo.append(arg)
            if op in ("JMP", "RET", "HALT"):
                break
            pc = nxt
    return out


listing = disassemble(image)
assert any(op == "DIV" for op, _ in listing.values())

# ---- constants read from the machine itself after a tiny run
m = vm.Machine(image, [1])
m.run()
P = m.mem[0x37E]
TABLE = [m.mem[0x400 + i] for i in range(7)]
TABLE = [t - P if t > P // 2 else t for t in TABLE]
assert P == 1_000_000_007


def w(e):
    return TABLE[(e + 3) % 7]


def fast(n):
    period = sum(TABLE)
    pre = [0]
    for r in range(1, 7):
        pre.append(pre[-1] + w(r))

    def W(x):
        return (x // 7) * period + pre[x % 7]

    def S2(x):
        return x * (x + 1) * (2 * x + 1) // 6

    total, e = 0, 1
    while e <= n:
        q = n // e
        last = n // q
        total += (W(last) - W(e - 1)) * S2(q)
        e = last + 1
    return total % P


for line in open("data/samples.txt").read().splitlines()[1:]:
    n, out = (int(x) for x in line.split("->"))
    assert fast(n) == out, (n, fast(n), out)
for n in range(1, 120):
    assert fast(n) == vm.run(image, [n])[0], n
print(fast(9_876_543_210_123))
