"""A second KESTREL-16 emulator, written from SPEC.md sections 9 to 14 alone, run on the memory images
that the reference assembler produces for every input and example. Its answer lines must equal the
reference's. It shares no emulator code with solution.py (only solution.assemble is used, to get the
image). Run from the task folder: python -I check_emu.py"""
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import solution as S  # noqa: E402

M16 = 0xFFFF
NAMES = ("HALT NOP MOV ST ADD ADC SUB SBC CMP AND OR XOR TST SHL SHR SAR ROL ROR MUL MULS DIVU MODU DIVS MODS NEG NOT "
         "LEA PUSH POP JMP CALL RET RETI JZ JNZ JC JNC JN JNN JV JNV JLT JGE JLE JGT JLEU JGTU DJNZ EI DI IN PUTC PUTN "
         "SETT GETF SETF SWAP").split()
assert len(NAMES) == 0x39
SRC_OPS = {"MOV", "ADD", "ADC", "SUB", "SBC", "CMP", "AND", "OR", "XOR", "TST", "SHL", "SHR", "SAR", "ROL", "ROR",
           "MUL", "MULS", "DIVU", "MODU", "DIVS", "MODS", "NEG", "NOT", "PUSH", "PUTC", "PUTN", "SETT", "SETF", "SWAP"}
MEM_OPS = {"ST", "LEA"}
CONDS = {"JZ", "JNZ", "JC", "JNC", "JN", "JNN", "JV", "JNV", "JLT", "JGE", "JLE", "JGT", "JLEU", "JGTU"}
TGT_OPS = {"JMP", "CALL", "DJNZ"} | CONDS
READS_RA = {"ST", "ADD", "ADC", "SUB", "SBC", "CMP", "AND", "OR", "XOR", "TST", "SHL", "SHR", "SAR", "ROL", "ROR",
            "MUL", "MULS", "DIVU", "MODU", "DIVS", "MODS", "DJNZ"}
STACK_OPS = {"PUSH", "POP", "CALL", "RET", "RETI"}


def sx(x):
    return x - 0x10000 if x & 0x8000 else x


class Emu:
    def __init__(self, mem, entry, queue):
        self.m = list(mem)
        self.r = [0] * 8
        self.pc = entry
        self.C = self.Z = self.N = self.V = self.IE = 0
        self.tags = [None] * 8
        self.period = 0
        self.fire = 0
        self.pending = False
        self.cycles = 0
        self.count = 0
        self.loaded = None
        self.q = list(queue)
        self.out = bytearray()

    # ---- cache cost model (12.3)
    def rd(self, addr):
        line, tag = (addr >> 2) & 7, addr >> 5
        if self.tags[line] == tag:
            self.cost += 1
        else:
            self.cost += 5
            self.tags[line] = tag
        return self.m[addr]

    def wr(self, addr, val):
        self.m[addr] = val & M16
        self.cost += 1 if self.tags[(addr >> 2) & 7] == addr >> 5 else 3

    def push(self, val):
        self.r[7] = (self.r[7] - 1) & M16
        self.wr(self.r[7], val)

    def pop(self):
        v = self.rd(self.r[7])
        self.r[7] = (self.r[7] + 1) & M16
        return v

    def flags(self):
        return self.C | self.Z << 1 | self.N << 2 | self.V << 3 | self.IE << 4

    def setflags(self, w):
        self.C, self.Z, self.N, self.V, self.IE = w & 1, w >> 1 & 1, w >> 2 & 1, w >> 3 & 1, w >> 4 & 1

    def zn(self, r):
        self.Z = 1 if r == 0 else 0
        self.N = r >> 15 & 1

    def entry(self, vector, ra):
        """13.2; returns its cost."""
        saved = self.cost
        self.cost = 4
        self.push(ra)
        self.push(self.flags())
        self.IE = 0
        self.pc = self.m[vector]
        self.loaded = None
        c = self.cost
        self.cost = saved
        return c

    def timer_update(self):
        if self.period > 0:
            while self.fire <= self.cycles:
                self.pending = True
                self.fire += self.period

    def run(self):
        while True:
            if self.count >= 500_000:
                return "LIMIT"
            if self.pending and self.IE:
                self.pending = False
                self.cost = 0
                self.cycles += self.entry(0x0001, self.pc)
                self.timer_update()
            w = self.m[self.pc]
            op, A, B, M = w >> 10, w >> 7 & 7, w >> 4 & 7, w & 15
            if op >= 0x39:
                return "ILLEGAL"
            name = NAMES[op]
            has_opnd = name in SRC_OPS or name in MEM_OPS or name in TGT_OPS
            if has_opnd and M >= 8:
                return "ILLEGAL"
            if name in MEM_OPS and M in (0, 1, 7):
                return "ILLEGAL"
            here = self.pc
            words = 2 if has_opnd and M in (1, 3, 4) else 1
            ext = self.m[(self.pc + 1) & M16] if words == 2 else 0
            self.pc = (self.pc + words) & M16
            self.cost = words + (4 if name in ("MUL", "MULS") else 10 if name in ("DIVU", "MODU", "DIVS", "MODS") else 1)
            # load-use stall (12.4)
            reads = set()
            if name in READS_RA:
                reads.add(A)
            if has_opnd and M in (0, 2, 3, 5, 6):
                reads.add(B)
            if name in STACK_OPS:
                reads.add(7)
            if self.loaded is not None and self.loaded in reads:
                self.cost += 1
            new_loaded = None
            a = self.r[A] if name in READS_RA else None
            v = ea = None
            if has_opnd:
                if M == 0:
                    v = self.r[B]
                elif M == 1:
                    v = ext
                elif M == 7:
                    v = B
                else:
                    if M == 2:
                        ea = self.r[B]
                    elif M == 3:
                        ea = (self.r[B] + ext) & M16
                    elif M == 4:
                        ea = ext
                    elif M == 5:
                        ea = self.r[B]
                        self.r[B] = (self.r[B] + 1) & M16
                    else:
                        self.r[B] = (self.r[B] - 1) & M16
                        ea = self.r[B]
                    if name not in MEM_OPS:
                        v = self.rd(ea)
            fault = False
            stop = None
            if name == "HALT":
                stop = "HALT"
            elif name == "NOP":
                pass
            elif name == "MOV":
                self.r[A] = v
                self.zn(v)
                if M in (2, 3, 4, 5, 6):
                    new_loaded = A
            elif name == "ST":
                self.wr(ea, a)
            elif name == "LEA":
                self.r[A] = ea
            elif name == "SWAP":
                r = ((v & 0xFF) << 8) | (v >> 8)
                self.r[A] = r
                self.zn(r)
            elif name == "PUSH":
                self.push(v)
            elif name == "POP":
                val = self.pop()
                self.r[A] = val
                new_loaded = A
            elif name in ("ADD", "ADC"):
                cin = self.C if name == "ADC" else 0
                r = a + v + cin
                self.C = 1 if r > M16 else 0
                self.V = 0 if -32768 <= sx(a) + sx(v) + cin <= 32767 else 1
                self.r[A] = r & M16
                self.zn(r & M16)
            elif name in ("SUB", "SBC", "CMP", "NEG"):
                if name == "NEG":
                    a = 0
                cin = self.C if name == "SBC" else 0
                r = a - v - cin
                self.C = 1 if r < 0 else 0
                self.V = 0 if -32768 <= sx(a) - sx(v) - cin <= 32767 else 1
                self.zn(r & M16)
                if name != "CMP":
                    self.r[A] = r & M16
            elif name == "MUL":
                p = a * v
                self.C = self.V = 1 if p > M16 else 0
                self.r[A] = p & M16
                self.zn(p & M16)
            elif name == "MULS":
                p = sx(a) * sx(v)
                self.C = self.V = 0 if -32768 <= p <= 32767 else 1
                self.r[A] = p & M16
                self.zn(p & M16)
            elif name in ("DIVU", "MODU", "DIVS", "MODS"):
                if v == 0:
                    fault = True
                else:
                    self.C = self.V = 0
                    if name == "DIVU":
                        r = a // v
                    elif name == "MODU":
                        r = a % v
                    else:
                        n, d = sx(a), sx(v)
                        q = abs(n) // abs(d) * (1 if (n < 0) == (d < 0) else -1)
                        if name == "DIVS":
                            if q == 32768:
                                r = 0x8000
                                self.V = 1
                            else:
                                r = q & M16
                        else:
                            r = (n - d * q) & M16
                    self.r[A] = r
                    self.zn(r)
            elif name in ("AND", "OR", "XOR", "TST"):
                r = a & v if name in ("AND", "TST") else a | v if name == "OR" else a ^ v
                self.C = self.V = 0
                self.zn(r)
                if name != "TST":
                    self.r[A] = r
            elif name == "NOT":
                r = ~v & M16
                self.r[A] = r
                self.C = self.V = 0
                self.zn(r)
            elif name in ("SHL", "SHR", "SAR", "ROL", "ROR"):
                c = v & 15
                if c == 0:
                    self.zn(a)
                    self.V = 0
                else:
                    if name == "SHL":
                        r = (a << c) & M16
                        self.C = a >> (16 - c) & 1
                    elif name == "SHR":
                        r = a >> c
                        self.C = a >> (c - 1) & 1
                    elif name == "SAR":
                        r = (sx(a) >> c) & M16
                        self.C = a >> (c - 1) & 1
                    elif name == "ROL":
                        r = ((a << c) | (a >> (16 - c))) & M16
                        self.C = r & 1
                    else:
                        r = ((a >> c) | (a << (16 - c))) & M16
                        self.C = r >> 15 & 1
                    self.r[A] = r
                    self.zn(r)
                    self.V = 0
            elif name == "JMP":
                self.pc = v
                self.cost += 1
            elif name == "CALL":
                self.push(self.pc)
                self.pc = v
                self.cost += 1
            elif name == "RET":
                self.pc = self.pop()
                self.cost += 2
            elif name == "RETI":
                self.setflags(self.pop())
                self.pc = self.pop()
                self.cost += 2
            elif name in CONDS or name == "DJNZ":
                if name == "DJNZ":
                    nr = (a - 1) & M16
                    self.r[A] = nr
                    taken = nr != 0
                else:
                    C, Z, N, V = self.C, self.Z, self.N, self.V
                    taken = {"JZ": Z, "JNZ": not Z, "JC": C, "JNC": not C, "JN": N, "JNN": not N, "JV": V,
                             "JNV": not V, "JLT": N != V, "JGE": N == V, "JLE": Z or N != V,
                             "JGT": not Z and N == V, "JLEU": C or Z, "JGTU": not C and not Z}[name]
                predicted = v <= here
                self.cost += (1 if predicted else 3) if taken else (3 if predicted else 0)
                if taken:
                    self.pc = v
            elif name == "EI":
                self.IE = 1
            elif name == "DI":
                self.IE = 0
            elif name == "IN":
                if self.q:
                    self.r[A] = self.q.pop(0)
                    self.C = 0
                else:
                    self.r[A] = M16
                    self.C = 1
                self.zn(self.r[A])
            elif name == "PUTC":
                self.out.append(v & 0xFF)
            elif name == "PUTN":
                self.out += str(sx(v)).encode()
            elif name == "SETT":
                self.period = v
                self.pending = False
            elif name == "GETF":
                self.r[A] = self.flags()
            elif name == "SETF":
                self.setflags(v)
            else:
                raise AssertionError(name)
            self.loaded = new_loaded
            if fault:
                self.cost += self.entry(0x0002, self.pc)
            self.cycles += self.cost
            self.count += 1
            if stop:
                return stop
            if name == "SETT" and self.period > 0:
                self.fire = self.cycles + self.period
            self.timer_update()

    def answer(self, status):
        memb = b"".join(bytes((w >> 8, w & 0xFF)) for w in self.m)
        return f"{status} {self.cycles} {self.count} {zlib.crc32(bytes(self.out)):08x} {zlib.crc32(memb):08x}"


def main():
    bad = 0
    for folder in ("examples", "inputs"):
        base = os.path.join(HERE, "data", folder)
        for fn in sorted(os.listdir(base)):
            if not fn.endswith(".kas"):
                continue
            src = open(os.path.join(base, fn)).read()
            inp = os.path.join(base, fn[:-4] + ".in")
            qtext = open(inp).read() if os.path.exists(inp) else ""
            ref, _ = S.run_program(src, qtext)
            if ref.startswith("ERROR"):
                print("skip", fn, ref)
                continue
            mem, entry, _ = S.assemble(src)
            e = Emu(mem, entry, [int(t) & M16 for t in qtext.split()])
            mine = e.answer(e.run())
            ok = mine == ref
            bad += not ok
            print("ok " if ok else "BAD", fn, mine, "" if ok else "ref: " + ref)
    print("FAILURES:", bad)


main()
