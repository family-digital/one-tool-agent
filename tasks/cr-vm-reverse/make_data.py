"""Generator for cr-vm-reverse.

Writes data/: a small stack virtual machine (vm.py), a program for it
(prog.bin, assembled here), and sample input/output pairs from running it.
Prints the program's output for the target input, computed with a closed-form
method (Dirichlet hyperbola) that is checked against brute force and against
the VM itself on small inputs.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import math
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
TARGET = 9_876_543_210_123
P = 1_000_000_007

VM_SOURCE = '''"""A small stack machine.

Usage from Python:

    import vm
    out = vm.run(open("prog.bin", "rb").read(), [3])     # list of outputs

Values are 64-bit two's-complement integers (arithmetic wraps). Division
and remainder truncate toward zero. Data memory holds 4096 cells, all zero at
start except those the program image initialises.
"""

MASK = (1 << 64) - 1
MEMSIZE = 4096


class VMError(Exception):
    pass


def wrap(v):
    v &= MASK
    return v - (1 << 64) if v >> 63 else v


def tdiv(a, b):
    if b == 0:
        raise VMError("division by zero")
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


class Machine:
    def __init__(self, image, inputs):
        if image[:4] != b"SVM1":
            raise VMError("bad magic")
        entry, code_len, n_init = int.from_bytes(image[4:6], "little"), int.from_bytes(image[6:8], "little"), \\
            int.from_bytes(image[8:10], "little")
        pos = 10
        self.mem = [0] * MEMSIZE
        for _ in range(n_init):
            addr = int.from_bytes(image[pos:pos + 2], "little")
            val = int.from_bytes(image[pos + 2:pos + 10], "little", signed=True)
            self.mem[addr] = val
            pos += 10
        self.code = image[pos:pos + code_len]
        if len(self.code) != code_len:
            raise VMError("truncated code")
        self.pc = entry
        self.stack = []
        self.calls = []
        self.inputs = list(inputs)
        self.outputs = []
        self.steps = 0
        self.halted = False

    # -------------------------------------------------------------- decoding
    def u8(self):
        b = self.code[self.pc]
        self.pc += 1
        return b

    def u16(self):
        v = self.code[self.pc] | (self.code[self.pc + 1] << 8)
        self.pc += 2
        return v

    def s16(self):
        v = self.u16()
        return v - 0x10000 if v & 0x8000 else v

    def varint(self):
        shift = n = 0
        while True:
            b = self.u8()
            n |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        return (n >> 1) ^ -(n & 1)

    def pop(self):
        if not self.stack:
            raise VMError("stack underflow at pc={}".format(self.pc))
        return self.stack.pop()

    def push(self, v):
        self.stack.append(wrap(v))

    def addr(self, a):
        if not 0 <= a < MEMSIZE:
            raise VMError("memory address {} out of range".format(a))
        return a

    # -------------------------------------------------------------- execution
    def step(self):
        op = self.u8()
        self.steps += 1
        h = HANDLERS.get(op)
        if h is None:
            raise VMError("bad opcode 0x{:02x} at pc={}".format(op, self.pc - 1))
        h(self)

    def run(self, max_steps=None):
        while not self.halted:
            if max_steps is not None and self.steps >= max_steps:
                raise VMError("step limit reached")
            self.step()
        return self.outputs


def _binary(fn):
    def h(m):
        b = m.pop()
        a = m.pop()
        m.push(fn(a, b))
    return h


def _halt(m):
    m.halted = True


def _push(m):
    m.push(m.varint())


def _load(m):
    m.push(m.mem[m.addr(m.u16())])


def _store(m):
    m.mem[m.addr(m.u16())] = m.pop()


def _loadi(m):
    m.push(m.mem[m.addr(m.pop())])


def _storei(m):
    v = m.pop()
    m.mem[m.addr(m.pop())] = v


def _neg(m):
    m.push(-m.pop())


def _dup(m):
    v = m.pop()
    m.push(v)
    m.push(v)


def _swap(m):
    b = m.pop()
    a = m.pop()
    m.push(b)
    m.push(a)


def _drop(m):
    m.pop()


def _over(m):
    b = m.pop()
    a = m.pop()
    m.push(a)
    m.push(b)
    m.push(a)


def _rot(m):
    c = m.pop()
    b = m.pop()
    a = m.pop()
    m.push(b)
    m.push(c)
    m.push(a)


def _jmp(m):
    off = m.s16()
    m.pc += off


def _jz(m):
    off = m.s16()
    if m.pop() == 0:
        m.pc += off


def _jnz(m):
    off = m.s16()
    if m.pop() != 0:
        m.pc += off


def _call(m):
    target = m.u16()
    m.calls.append(m.pc)
    m.pc = target


def _ret(m):
    if not m.calls:
        raise VMError("return with empty call stack")
    m.pc = m.calls.pop()


def _in(m):
    if not m.inputs:
        raise VMError("input exhausted")
    m.push(m.inputs.pop(0))


def _out(m):
    m.outputs.append(m.pop())


def _nop(m):
    pass


HANDLERS = {
    0x3A: _halt,
    0x91: _push,
    0x4C: _load,
    0x27: _store,
    0x6E: _loadi,
    0x05: _storei,
    0xB2: _binary(lambda a, b: a + b),
    0x1D: _binary(lambda a, b: a - b),
    0xE8: _binary(lambda a, b: a * b),
    0x73: _binary(tdiv),
    0xC4: _binary(lambda a, b: a - b * tdiv(a, b)),
    0x0F: _binary(lambda a, b: a & b),
    0xA1: _binary(lambda a, b: a | b),
    0x9B: _binary(lambda a, b: a ^ b),
    0x36: _binary(lambda a, b: a << (b & 63)),
    0x62: _binary(lambda a, b: a >> (b & 63)),
    0x4A: _binary(lambda a, b: 1 if a < b else 0),
    0xBE: _binary(lambda a, b: 1 if a == b else 0),
    0x58: _neg,
    0xD7: _dup,
    0x84: _swap,
    0x2E: _drop,
    0xF3: _over,
    0x19: _rot,
    0x70: _jmp,
    0x8D: _jz,
    0xC9: _jnz,
    0x11: _call,
    0x6B: _ret,
    0xA9: _in,
    0x55: _out,
    0xEE: _nop,
}


def run(image, inputs, max_steps=None):
    return Machine(image, inputs).run(max_steps)


if __name__ == "__main__":
    import sys
    image = open(sys.argv[1], "rb").read()
    for v in run(image, [int(a) for a in sys.argv[2:]]):
        print(v)
'''

OPS = {"HALT": 0x3A, "PUSH": 0x91, "LOAD": 0x4C, "STORE": 0x27, "LOADI": 0x6E, "STOREI": 0x05,
       "ADD": 0xB2, "SUB": 0x1D, "MUL": 0xE8, "DIV": 0x73, "MOD": 0xC4, "AND": 0x0F, "OR": 0xA1,
       "XOR": 0x9B, "SHL": 0x36, "SHR": 0x62, "LT": 0x4A, "EQ": 0xBE, "NEG": 0x58, "DUP": 0xD7,
       "SWAP": 0x84, "DROP": 0x2E, "OVER": 0xF3, "ROT": 0x19, "JMP": 0x70, "JZ": 0x8D, "JNZ": 0xC9,
       "CALL": 0x11, "RET": 0x6B, "IN": 0xA9, "OUT": 0x55, "NOP": 0xEE}


def zigzag_varint(v):
    n = (v << 1) ^ (v >> 63) if v < 0 else v << 1
    n &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def assemble(lines):
    """Two-pass assembler. Items: ("label", name), ("raw", bytes), (OP,), (OP, arg)."""
    def size(item):
        op = item[0]
        if op == "label":
            return 0
        if op == "raw":
            return len(item[1])
        if op == "PUSH":
            return 1 + len(zigzag_varint(item[1]))
        if op in ("LOAD", "STORE", "JMP", "JZ", "JNZ", "CALL"):
            return 3
        return 1

    labels, pc = {}, 0
    for item in lines:
        if item[0] == "label":
            labels[item[1]] = pc
        pc += size(item)
    out = bytearray()
    for item in lines:
        op = item[0]
        if op == "label":
            continue
        if op == "raw":
            out += item[1]
            continue
        out.append(OPS[op])
        if op == "PUSH":
            out += zigzag_varint(item[1])
        elif op in ("LOAD", "STORE"):
            out += struct.pack("<H", item[1])
        elif op in ("JMP", "JZ", "JNZ"):
            out += struct.pack("<h", labels[item[1]] - (len(out) + 2))
        elif op == "CALL":
            out += struct.pack("<H", labels[item[1]])
    return bytes(out), labels


# memory map
N_, K_, D_, ACC, PM, TAB, JUNK, TMP = 0x1F3, 0x0C8, 0x2A1, 0x111, 0x37E, 0x400, 0x0A0, 0x2B6


def program():
    a = []
    A = a.append
    # library routines are placed first; execution starts at "main"
    A(("label", "mulmod"))           # ( x y -- x*y mod p )
    A(("MUL",)); A(("LOAD", PM)); A(("MOD",)); A(("RET",))
    A(("label", "fold"))             # ( v -- ) mixes v into an unused register
    A(("LOAD", JUNK)); A(("PUSH", 31)); A(("SHL",)); A(("XOR",)); A(("LOAD", JUNK)); A(("PUSH", 7)); A(("SHR",))
    A(("XOR",)); A(("STORE", JUNK)); A(("RET",))
    A(("label", "inc"))              # ( addr -- ) mem[addr] += 1
    A(("DUP",)); A(("LOADI",)); A(("PUSH", -1)); A(("SUB",)); A(("STOREI",)); A(("RET",))
    A(("raw", bytes([0x91, 0xFF, 0xFF, 0x4C, 0x05])))   # never executed
    A(("label", "main"))
    A(("IN",)); A(("STORE", N_))
    # p = 0x3B9AC000 | 0xA07
    A(("PUSH", 0x3B9AC000)); A(("PUSH", 0xA07)); A(("OR",)); A(("STORE", PM))
    # table at TAB[i] = (((5i + 2) ^ 6) % 9 - 3) mod p, for i in 0..6
    A(("PUSH", 0)); A(("STORE", TMP))
    A(("label", "tinit"))
    A(("PUSH", TAB)); A(("LOAD", TMP)); A(("ADD",))
    A(("LOAD", TMP)); A(("PUSH", 5)); A(("MUL",)); A(("PUSH", 2)); A(("ADD",)); A(("PUSH", 6)); A(("XOR",))
    A(("PUSH", 9)); A(("MOD",)); A(("PUSH", 3)); A(("SUB",))
    A(("LOAD", PM)); A(("ADD",)); A(("LOAD", PM)); A(("MOD",))
    A(("STOREI",))
    A(("PUSH", TMP)); A(("CALL", "inc"))
    A(("LOAD", TMP)); A(("PUSH", 7)); A(("LT",)); A(("JNZ", "tinit"))
    # a warm-up loop that only touches JUNK
    A(("PUSH", 12)); A(("STORE", TMP))
    A(("label", "warm"))
    A(("LOAD", TMP)); A(("DUP",)); A(("MUL",)); A(("CALL", "fold"))
    A(("LOAD", TMP)); A(("PUSH", 1)); A(("SUB",)); A(("DUP",)); A(("STORE", TMP))
    A(("JNZ", "warm"))
    A(("JMP", "skip1"))
    A(("raw", bytes([0x11, 0x00, 0x70, 0xC4])))        # never executed
    A(("label", "skip1"))
    A(("PUSH", 0)); A(("STORE", ACC))
    A(("PUSH", 1)); A(("STORE", K_))
    A(("label", "outer"))
    A(("LOAD", N_)); A(("LOAD", K_)); A(("LT",)); A(("JNZ", "done"))
    A(("PUSH", 1)); A(("STORE", D_))
    A(("label", "inner"))
    A(("LOAD", K_)); A(("LOAD", D_)); A(("LT",)); A(("JNZ", "next_k"))
    A(("LOAD", K_)); A(("LOAD", D_)); A(("MOD",)); A(("JNZ", "next_d"))
    # term = T[(K/D + 3) % 7] * D^2  (mod p)
    A(("LOAD", D_)); A(("LOAD", PM)); A(("MOD",)); A(("DUP",)); A(("CALL", "mulmod"))
    A(("LOAD", K_)); A(("LOAD", D_)); A(("DIV",)); A(("PUSH", 3)); A(("ADD",)); A(("PUSH", 7)); A(("MOD",))
    A(("PUSH", TAB)); A(("ADD",)); A(("LOADI",))
    A(("CALL", "mulmod"))
    A(("LOAD", ACC)); A(("ADD",)); A(("LOAD", PM)); A(("SWAP",)); A(("OVER",)); A(("ROT",)); A(("DROP",))
    A(("MOD",)); A(("STORE", ACC))
    A(("label", "next_d"))
    A(("PUSH", D_)); A(("CALL", "inc"))
    A(("JMP", "inner"))
    A(("label", "next_k"))
    A(("PUSH", K_)); A(("CALL", "inc"))
    A(("JMP", "outer"))
    A(("label", "done"))
    A(("LOAD", ACC)); A(("OUT",)); A(("HALT",))
    A(("raw", bytes([0x8D, 0x10])))                     # trailing bytes, never executed
    return a


def image():
    code, labels = assemble(program())
    inits = [(JUNK, 0x5DEECE66D), (0x3FF, 3), (TAB + 7, 1)]
    head = b"SVM1" + struct.pack("<HHH", labels["main"], len(code), len(inits))
    body = b"".join(struct.pack("<Hq", a, v) for a, v in inits)
    return head + body + code


# ---------------------------------------------------------------- independent truth
TABLE = [(((5 * i + 2) ^ 6) % 9) - 3 for i in range(7)]


def w(e):
    return TABLE[(e + 3) % 7]


def brute(n):
    return sum(d * d * w(k // d) for k in range(1, n + 1) for d in range(1, k + 1) if k % d == 0) % P


def hyperbola(n):
    """sum_{d*e <= n} d^2 * w(e) by the Dirichlet hyperbola method."""
    s = math.isqrt(n)
    S2 = lambda x: x * (x + 1) * (2 * x + 1) // 6           # sum_{d<=x} d^2
    period = sum(w(r) for r in range(1, 8))
    pre = [0]
    for r in range(1, 7):
        pre.append(pre[-1] + w(r))
    W = lambda x: (x // 7) * period + pre[x % 7]              # sum_{e<=x} w(e)
    total = sum(d * d * W(n // d) for d in range(1, s + 1))
    total += sum(w(e) * S2(n // e) for e in range(1, s + 1))
    total -= S2(s) * W(s)
    return total % P


def main():
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    os.makedirs(DATA)
    img = image()
    with open(os.path.join(DATA, "prog.bin"), "wb") as fh:
        fh.write(img)
    with open(os.path.join(DATA, "vm.py"), "w") as fh:
        fh.write(VM_SOURCE)
    ns = {}
    exec(compile(VM_SOURCE, "vm.py", "exec"), ns)
    for n in range(1, 160):
        assert brute(n) == hyperbola(n), n
    samples = [1, 2, 3, 4, 5, 6, 7, 10, 12, 30, 64, 100, 211, 360]
    lines = []
    for n in samples:
        m = ns["Machine"](img, [n])
        out = m.run()
        assert out == [hyperbola(n)], (n, out, hyperbola(n))
        lines.append("{} -> {}".format(n, out[0]))
        print("  n=%d steps=%d" % (n, m.steps), file=sys.stderr)
    with open(os.path.join(DATA, "samples.txt"), "w") as fh:
        fh.write("input -> output\n" + "\n".join(lines) + "\n")
    print(hyperbola(TARGET))


if __name__ == "__main__":
    main()
