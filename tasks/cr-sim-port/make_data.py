"""Generator for cr-sim-port.

Writes data/: a specification of a warehouse simulation, a Python port of it
with five planted deviations, three configurations, and reference output of
the original program (two full event traces for the small configuration and
summary lines for small and medium runs). Prints the large configuration's
summary for seed 2026 as computed by the correct port.
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import importlib
import itertools
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
TARGET_SEED = 2026

SRC = {}

SRC["whsim/__init__.py"] = '''"""whsim: Python port of the warehouse fulfilment simulator. See SPEC.md."""
'''

SRC["whsim/rng.py"] = '''MASK64 = (1 << 64) - 1


def splitmix64(x):
    z = (x + 0x9E3779B97F4A7C15) & MASK64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    return z ^ (z >> 31)


class XorShift64Star:
    def __init__(self, seed):
        self.state = splitmix64(seed & MASK64) or 1

    def next64(self):
        x = self.state
        x ^= x >> 12
        x ^= (x << 25) & MASK64
        x ^= x >> 27
        self.state = x
        return (x * 0x2545F4914F6CDD1D) & MASK64

    def next32(self):
        return self.next64() >> 32

    def uniform(self, n):
        """An integer in [0, n)."""
        return (self.next32() * n) >> 32

    def unit(self):
        """A float in [0, 1)."""
        return self.next32() / 4294967296.0
'''

SRC["whsim/config.py"] = '''import json
from dataclasses import dataclass, fields
from typing import List


@dataclass(frozen=True)
class Config:
    horizon: int
    pickers: int
    packers: int
    mean_gap: float
    p_express: float
    max_lines: int
    zone_travel: List[int]
    per_item: int
    base_pick: int
    pack_base: int
    pack_per_line: int
    express_sla: int
    standard_sla: int
    queue_cap: int
    break_first: int
    break_stagger: int
    break_interval: int
    break_len: int


def load(path):
    with open(path) as fh:
        raw = json.load(fh)
    names = {f.name for f in fields(Config)}
    missing = names - set(raw)
    extra = set(raw) - names
    if missing or extra:
        raise ValueError("{}: missing keys {}, unknown keys {}".format(path, sorted(missing), sorted(extra)))
    return Config(**raw)
'''

SRC["whsim/model.py"] = '''from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass
class Order:
    id: int
    arrival: int
    express: bool
    lines: List[Tuple[int, int]]      # (zone, qty)
    due: int
    pick_time: int
    pack_time: int


@dataclass
class Picker:
    id: int
    order: Optional[Order] = None
    on_break: bool = False
    break_pending: bool = False

    @property
    def idle(self):
        return self.order is None and not self.on_break


@dataclass
class Packer:
    id: int
    order: Optional[Order] = None

    @property
    def idle(self):
        return self.order is None
'''

SRC["whsim/events.py"] = '''import heapq

PACK_DONE = "PACK_DONE"
PICK_DONE = "PICK_DONE"
BREAK_END = "BREAK_END"
BREAK = "BREAK"
ARRIVAL = "ARRIVAL"

# events at the same time are handled in this order of kind
RANK = {PACK_DONE: 0, PICK_DONE: 1, BREAK_END: 2, BREAK: 3, ARRIVAL: 4}


class EventQueue:
    def __init__(self):
        self._heap = []
        self._seq = 0

    def push(self, time, kind, subject):
        self._seq += 1
        heapq.heappush(self._heap, (time, RANK[kind], self._seq, kind, subject))

    def pop(self):
        time, _, _, kind, subject = heapq.heappop(self._heap)
        return time, kind, subject

    def __len__(self):
        return len(self._heap)
'''

SRC["whsim/orders.py"] = '''import math

from .model import Order


class OrderFactory:
    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.rng = rng
        self.next_id = 1

    def next_gap(self):
        u = self.rng.unit()
        return 1 + int(math.floor(-self.cfg.mean_gap * math.log(1.0 - u)))

    def make(self, t):
        cfg, rng = self.cfg, self.rng
        express = rng.unit() < cfg.p_express
        n_lines = 1 + rng.uniform(cfg.max_lines)
        lines = []
        for _ in range(n_lines):
            zone = rng.uniform(len(cfg.zone_travel))
            qty = 1 + rng.uniform(3)
            lines.append((zone, qty))
        pick = cfg.base_pick + sum(cfg.zone_travel[z] + q * cfg.per_item for z, q in lines)
        pack = cfg.pack_base + n_lines * cfg.pack_per_line
        due = t + (cfg.express_sla if express else cfg.standard_sla)
        order = Order(self.next_id, t, express, lines, due, pick, pack)
        self.next_id += 1
        return order
'''

SRC["whsim/dispatch.py"] = '''import heapq


class WaitingQueue:
    """Orders waiting for a picker: earliest due time first, then lowest order id."""

    def __init__(self, cap):
        self.cap = cap
        self._heap = []

    def admit(self, order):
        """Queue the order, or refuse it; returns True when queued."""
        if len(self._heap) >= self.cap and not order.express:
            return False
        heapq.heappush(self._heap, (order.due, order.id, order))
        return True

    def pop(self):
        return heapq.heappop(self._heap)[2]

    def __len__(self):
        return len(self._heap)
'''

SRC["whsim/pools.py"] = '''from collections import deque

from .model import Packer, Picker


class PickerPool:
    def __init__(self, n):
        self.pickers = [Picker(i) for i in range(n)]

    def idle(self):
        for p in self.pickers:
            if p.idle:
                return p
        return None

    def __getitem__(self, i):
        return self.pickers[i]


class PackerPool:
    def __init__(self, n):
        self.packers = [Packer(i) for i in range(n)]
        self.fifo = deque()

    def idle(self):
        for p in self.packers:
            if p.idle:
                return p
        return None

    def __getitem__(self, i):
        return self.packers[i]
'''

SRC["whsim/metrics.py"] = '''MOD = (1 << 61) - 1


class Metrics:
    def __init__(self):
        self.completed = 0
        self.late = 0
        self.lateness = 0
        self.rejected = 0
        self.breaks = 0
        self.max_queue = 0
        self.checksum = 0

    def complete(self, order, t):
        self.completed += 1
        if t > order.due:
            self.late += 1
            self.lateness += t - order.due
        self.checksum = (self.checksum * 1_000_003 + order.id * 7 + t) % MOD

    def summary(self):
        return ("completed={} late={} rejected={} breaks={} lateness={} max_queue={} checksum={}"
                .format(self.completed, self.late, self.rejected, self.breaks, self.lateness,
                        self.max_queue, self.checksum))
'''

SRC["whsim/sim.py"] = '''from . import events as E
from .dispatch import WaitingQueue
from .metrics import Metrics
from .orders import OrderFactory
from .pools import PackerPool, PickerPool
from .rng import XorShift64Star


class Simulation:
    def __init__(self, cfg, seed, trace=False):
        self.cfg = cfg
        self.rng = XorShift64Star(seed)
        self.events = E.EventQueue()
        self.factory = OrderFactory(cfg, self.rng)
        self.waiting = WaitingQueue(cfg.queue_cap)
        self.pickers = PickerPool(cfg.pickers)
        self.packers = PackerPool(cfg.packers)
        self.metrics = Metrics()
        self.trace_on = trace
        self.trace = []

    def log(self, t, kind, text):
        if self.trace_on:
            self.trace.append("{} {} {}".format(t, kind, text))

    # ---------------------------------------------------------------- run
    def run(self):
        cfg = self.cfg
        first = self.factory.next_gap()
        if first < cfg.horizon:
            self.events.push(first, E.ARRIVAL, None)
        for p in self.pickers.pickers:
            t = cfg.break_first + p.id * cfg.break_stagger
            if t < cfg.horizon:
                self.events.push(t, E.BREAK, p.id)
        handlers = {E.ARRIVAL: self.on_arrival, E.PICK_DONE: self.on_pick_done,
                    E.PACK_DONE: self.on_pack_done, E.BREAK: self.on_break,
                    E.BREAK_END: self.on_break_end}
        while len(self.events):
            t, kind, subject = self.events.pop()
            handlers[kind](t, subject)
        return self.metrics

    # ---------------------------------------------------------------- picking
    def on_arrival(self, t, _):
        order = self.factory.make(t)
        gap = self.factory.next_gap()
        if t + gap < self.cfg.horizon:
            self.events.push(t + gap, E.ARRIVAL, None)
        picker = self.pickers.idle()
        if picker is not None:
            self.start_pick(picker, order, t)
            where = "picker {}".format(picker.id)
        elif self.waiting.admit(order):
            self.metrics.max_queue = max(self.metrics.max_queue, len(self.waiting))
            where = "queue {}".format(len(self.waiting))
        else:
            self.metrics.rejected += 1
            where = "rejected"
        self.log(t, E.ARRIVAL, "order={} express={} lines={} due={} -> {}".format(
            order.id, int(order.express), len(order.lines), order.due, where))

    def start_pick(self, picker, order, t):
        picker.order = order
        self.events.push(t + order.pick_time, E.PICK_DONE, picker.id)

    def on_pick_done(self, t, pid):
        picker = self.pickers[pid]
        order = picker.order
        picker.order = None
        packer = self.packers.idle()
        if packer is not None:
            self.start_pack(packer, order, t)
            where = "packer {}".format(packer.id)
        else:
            self.packers.fifo.append(order)
            where = "fifo {}".format(len(self.packers.fifo))
        self.log(t, E.PICK_DONE, "picker={} order={} -> {}".format(pid, order.id, where))
        self.picker_free(picker, t)

    def picker_free(self, picker, t):
        if picker.break_pending:
            picker.break_pending = False
            self.start_break(picker, t)
        elif len(self.waiting):
            order = self.waiting.pop()
            self.start_pick(picker, order, t)
            self.log(t, "TAKE", "picker={} order={}".format(picker.id, order.id))

    # ---------------------------------------------------------------- breaks
    def on_break(self, t, pid):
        picker = self.pickers[pid]
        following = t + self.cfg.break_interval
        if following < self.cfg.horizon:
            self.events.push(following, E.BREAK, pid)
        if picker.order is not None:
            picker.break_pending = True
            self.log(t, E.BREAK, "picker={} deferred".format(pid))
        elif not picker.on_break:
            self.start_break(picker, t)

    def start_break(self, picker, t):
        picker.on_break = True
        self.metrics.breaks += 1
        self.events.push(t + self.cfg.break_len, E.BREAK_END, picker.id)
        self.log(t, E.BREAK, "picker={} starts".format(picker.id))

    def on_break_end(self, t, pid):
        picker = self.pickers[pid]
        picker.on_break = False
        self.log(t, E.BREAK_END, "picker={}".format(pid))
        self.picker_free(picker, t)

    # ---------------------------------------------------------------- packing
    def start_pack(self, packer, order, t):
        packer.order = order
        self.events.push(t + order.pack_time, E.PACK_DONE, packer.id)

    def on_pack_done(self, t, kid):
        packer = self.packers[kid]
        order = packer.order
        packer.order = None
        self.metrics.complete(order, t)
        self.log(t, E.PACK_DONE, "packer={} order={} late={}".format(kid, order.id, max(0, t - order.due)))
        if self.packers.fifo:
            self.start_pack(packer, self.packers.fifo.popleft(), t)
'''

SRC["whsim/cli.py"] = '''import sys

from .config import load
from .sim import Simulation


def run(config_path, seed, trace=False):
    """Run one simulation; returns (summary line, trace lines)."""
    sim = Simulation(load(config_path), seed, trace=trace)
    metrics = sim.run()
    return metrics.summary(), sim.trace


if __name__ == "__main__":
    summary, lines = run(sys.argv[1], int(sys.argv[2]), trace="--trace" in sys.argv)
    for line in lines:
        print(line)
    print(summary)
'''

SPEC = r'''# Warehouse fulfilment simulator: specification

This is the specification of the original simulator (written in another
language). Its output, reproduced in `reference/`, is authoritative; the
Python port in `whsim/` is meant to reproduce it exactly, line for line.
All times are integer seconds from the start of the run.

## 1. Random numbers

A single generator is used for every random draw, in the order this document
gives.

* Seeding: `state = splitmix64(seed)`; a state of 0 is replaced by 1.
  `splitmix64(x)`: `z = x + 0x9E3779B97F4A7C15`;
  `z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9`; `z = (z ^ (z >> 27)) * 0x94D049BB133111EB`;
  result `z ^ (z >> 31)`. All arithmetic modulo 2^64.
* `next64()` (xorshift64*): `x = state; x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
  state = x; return x * 0x2545F4914F6CDD1D` (modulo 2^64).
* `next32()` is the high 32 bits of `next64()`.
* `uniform(n)` = `(next32() * n) >> 32`, an integer in [0, n).
* `unit()` = `next32() / 2^32`, a float in [0, 1).

## 2. Orders

* Gaps between arrivals: `gap = 1 + floor(-mean_gap * ln(1 - unit()))`
  (natural logarithm, IEEE double arithmetic).
* At the start of the run, before anything else, one gap is drawn; the first
  order arrives at time `gap`.
* When an order arrives at time t, its draws are, in this order:
  `express = unit() < p_express`; `n_lines = 1 + uniform(max_lines)`; then for
  each line `zone = uniform(len(zone_travel))` followed by `qty = 1 + uniform(3)`.
  Only after these, the gap to the next arrival is drawn; the next arrival is
  scheduled at `t + gap` if that is before `horizon` (arrivals stop otherwise).
* Order ids are 1, 2, 3, ... in arrival order.
* `due = t + express_sla` for express orders, `t + standard_sla` otherwise.
* Picking takes `base_pick + sum over lines of (zone_travel[zone] + qty * per_item)`.
* Packing takes `pack_base + n_lines * pack_per_line`.

## 3. Picking

* There are `pickers` pickers, ids 0, 1, ... A picker is *idle* when it holds
  no order and is not on a break.
* An arriving order goes to the idle picker with the lowest id. If no picker
  is idle, it joins the waiting queue, unless the queue already holds
  `queue_cap` or more orders and the order is a standard (not express) order:
  then it is rejected (counted, and never processed). Express orders are
  always admitted to the queue, however long it is.
* The waiting queue is served by earliest due time, then lowest order id.
* When a picker finishes picking an order, the order goes to packing (section
  4); then, if the picker has a deferred break (section 5), the break starts
  now; otherwise, if the waiting queue is not empty, the picker takes the next
  order from it immediately.

## 4. Packing

* There are `packers` packers, ids 0, 1, ... A picked order goes to the idle
  packer with the lowest id, or, if none is idle, to the end of a single
  first-in first-out packing line.
* When a packer finishes, the order is complete at that time; then the packer
  takes the order at the head of the packing line, if any.

## 5. Breaks

* Picker i's breaks are scheduled at `break_first + i * break_stagger`, then
  every `break_interval` seconds after that: the k-th scheduled break of
  picker i is at `break_first + i * break_stagger + k * break_interval`,
  whether or not earlier breaks were deferred. Breaks are scheduled only
  at times before `horizon`.
* At a scheduled break time, an idle picker starts a break at once. A picker
  that holds an order defers the break: it starts the break as soon as it
  finishes that order (section 3). A break lasts `break_len` seconds; when it
  ends the picker serves the waiting queue like a picker that has just
  finished an order.

## 6. Event order

The simulation processes events in time order. Events at the same time are
processed in this order of kind: pack completion, pick completion, break end,
scheduled break, arrival. Events of the same kind at the same time are
processed in the order they were scheduled. The run ends when no events remain.

## 7. Output

The run prints one summary line:

    completed=C late=L rejected=R breaks=B lateness=S max_queue=Q checksum=X

* C: completed orders. L: completed orders whose completion time is after
  their due time; S: the sum over those of (completion - due).
* R: rejected orders. B: breaks started.
* Q: the largest length of the waiting queue right after an order joined it.
* X: start at 0; at each completion, in completion order,
  `X = (X * 1000003 + order_id * 7 + completion_time) mod (2^61 - 1)`.

With tracing on, the original also writes one line per handled event (the
format is visible in `reference/`).
'''

CONFIGS = {
    "small": dict(horizon=6000, pickers=3, packers=2, mean_gap=42.0, p_express=0.15, max_lines=4,
                  zone_travel=[20, 35, 50, 80], per_item=6, base_pick=30, pack_base=25, pack_per_line=9,
                  express_sla=1800, standard_sla=14400, queue_cap=200, break_first=7200,
                  break_stagger=600, break_interval=7200, break_len=900),
    "medium": dict(horizon=28800, pickers=4, packers=2, mean_gap=33.0, p_express=0.12, max_lines=4,
                   zone_travel=[20, 35, 50, 80], per_item=6, base_pick=30, pack_base=25, pack_per_line=9,
                   express_sla=700, standard_sla=2400, queue_cap=40, break_first=5400,
                   break_stagger=420, break_interval=7200, break_len=900),
    "large": dict(horizon=259200, pickers=6, packers=3, mean_gap=29.0, p_express=0.1, max_lines=5,
                  zone_travel=[18, 30, 44, 61, 95], per_item=5, base_pick=28, pack_base=22, pack_per_line=8,
                  express_sla=900, standard_sla=3000, queue_cap=70, break_first=4500,
                  break_stagger=300, break_interval=6300, break_len=1200),
}

BUGS = [
    # 0: low half of next64 instead of high half
    ("whsim/rng.py", "        return self.next64() >> 32\n", "        return self.next64() & 0xFFFFFFFF\n"),
    # 1: ln(u) instead of ln(1 - u)
    ("whsim/orders.py", "math.log(1.0 - u)", "math.log(u)"),
    # 2: arrivals ranked before pick completions
    ("whsim/events.py", "RANK = {PACK_DONE: 0, PICK_DONE: 1, BREAK_END: 2, BREAK: 3, ARRIVAL: 4}",
     "RANK = {PACK_DONE: 0, ARRIVAL: 1, PICK_DONE: 2, BREAK_END: 3, BREAK: 4}"),
    # 3: express orders refused when the queue is full
    ("whsim/dispatch.py", "        if len(self._heap) >= self.cap and not order.express:\n",
     "        if len(self._heap) >= self.cap:\n"),
    # 4: the next break is scheduled from the actual start, not from the scheduled time
    ("whsim/sim.py", '''        picker = self.pickers[pid]
        following = t + self.cfg.break_interval
        if following < self.cfg.horizon:
            self.events.push(following, E.BREAK, pid)
        if picker.order is not None:''', '''        picker = self.pickers[pid]
        if picker.order is not None:'''),
    ("whsim/sim.py", '''        self.metrics.breaks += 1
        self.events.push(t + self.cfg.break_len, E.BREAK_END, picker.id)
''', '''        self.metrics.breaks += 1
        self.events.push(t + self.cfg.break_len, E.BREAK_END, picker.id)
        following = t + self.cfg.break_interval
        if following < self.cfg.horizon:
            self.events.push(following, E.BREAK, picker.id)
'''),
]
BUG_GROUPS = [[0], [1], [2], [3], [4, 5]]


def broken(src, idx):
    out = dict(src)
    for i in idx:
        path, old, new = BUGS[i]
        assert out[path].count(old) == 1, (path, old[:50])
        out[path] = out[path].replace(old, new)
    return out


def write_tree(root, files):
    for rel, text in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)


def load(root):
    for name in list(sys.modules):
        if name == "whsim" or name.startswith("whsim."):
            del sys.modules[name]
    sys.path.insert(0, root)
    try:
        return importlib.import_module("whsim.cli")
    finally:
        sys.path.remove(root)


def cfg_path(name):
    return os.path.join(DATA, "configs", name + ".json")


SUMMARY_RUNS = [("small", 1), ("small", 2), ("medium", 3), ("medium", 4), ("medium", 5)]


def main():
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    allbugs = [i for g in BUG_GROUPS for i in g]
    write_tree(DATA, broken(SRC, allbugs))
    with open(os.path.join(DATA, "SPEC.md"), "w") as fh:
        fh.write(SPEC)
    os.makedirs(os.path.join(DATA, "configs"))
    for name, cfg in CONFIGS.items():
        with open(cfg_path(name), "w") as fh:
            json.dump(cfg, fh, indent=2)
    os.makedirs(os.path.join(DATA, "reference"))
    with tempfile.TemporaryDirectory() as tmp:
        good_root = os.path.join(tmp, "good")
        write_tree(good_root, SRC)
        good = load(good_root)
        traces = {}
        for seed in (1, 2):
            summary, lines = good.run(cfg_path("small"), seed, trace=True)
            traces[seed] = lines + [summary]
            with open(os.path.join(DATA, "reference", "small_seed%d.trace" % seed), "w") as fh:
                fh.write("\n".join(lines + [summary]) + "\n")
        summaries = {}
        with open(os.path.join(DATA, "reference", "summaries.txt"), "w") as fh:
            for name, seed in SUMMARY_RUNS:
                s, _ = good.run(cfg_path(name), seed)
                summaries[(name, seed)] = s
                fh.write("{} seed={}: {}\n".format(name, seed, s))
        truth, _ = good.run(cfg_path("large"), TARGET_SEED)

        # what each bug, alone, does to the evidence the solver has
        for gi, group in enumerate(BUG_GROUPS):
            root = os.path.join(tmp, "g%d" % gi)
            write_tree(root, broken(SRC, group))
            mod = load(root)
            first_diff = []
            for seed in (1, 2):
                s, lines = mod.run(cfg_path("small"), seed, trace=True)
                got = lines + [s]
                d = next((i for i, (a, b) in enumerate(zip(got, traces[seed])) if a != b),
                         None if len(got) == len(traces[seed]) else min(len(got), len(traces[seed])))
                first_diff.append(d)
            med = [mod.run(cfg_path(n), sd)[0] != summaries[(n, sd)] for n, sd in SUMMARY_RUNS[2:]]
            print("  bug group %d: first trace divergence %s, medium summaries differ %s" % (gi, first_diff, med),
                  file=sys.stderr)
        # every combination of bug groups changes the target summary
        seen = {truth}
        for k in range(1, len(BUG_GROUPS) + 1):
            for combo in itertools.combinations(range(len(BUG_GROUPS)), k):
                idx = [i for g in combo for i in BUG_GROUPS[g]]
                root = os.path.join(tmp, "c" + "".join(map(str, combo)))
                write_tree(root, broken(SRC, idx))
                s, _ = load(root).run(cfg_path("large"), TARGET_SEED)
                assert s not in seen, ("collision", combo)
                seen.add(s)
    print("summary line:", truth, file=sys.stderr)
    fields = dict(kv.split("=") for kv in truth.split())
    print(",".join(fields[k] for k in ("completed", "late", "rejected", "breaks", "lateness", "checksum")))


if __name__ == "__main__":
    main()
