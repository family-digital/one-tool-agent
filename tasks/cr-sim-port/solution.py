"""Reference solution for cr-sim-port: align the port with SPEC.md and the reference output, then run the large case."""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import importlib
import os
import shutil
import sys
import tempfile

DATA = os.path.abspath("data")

FIXES = [
    # 1. next32 is the HIGH half of next64 (first trace line differs)
    ("whsim/rng.py", "        return self.next64() & 0xFFFFFFFF\n", "        return self.next64() >> 32\n"),
    # 2. gap = 1 + floor(-mean * ln(1 - u)) (first trace line still differs after fix 1)
    ("whsim/orders.py", "math.log(u)", "math.log(1.0 - u)"),
    # 3. same-time order: pack done, pick done, break end, break, arrival (trace diverges at a tie)
    ("whsim/events.py", "RANK = {PACK_DONE: 0, ARRIVAL: 1, PICK_DONE: 2, BREAK_END: 3, BREAK: 4}",
     "RANK = {PACK_DONE: 0, PICK_DONE: 1, BREAK_END: 2, BREAK: 3, ARRIVAL: 4}"),
    # 4. express orders are always admitted (medium summaries: rejected too high)
    ("whsim/dispatch.py", "        if len(self._heap) >= self.cap:\n",
     "        if len(self._heap) >= self.cap and not order.express:\n"),
    # 5. breaks follow the fixed schedule, deferred or not
    ("whsim/sim.py", """        self.events.push(t + self.cfg.break_len, E.BREAK_END, picker.id)
        following = t + self.cfg.break_interval
        if following < self.cfg.horizon:
            self.events.push(following, E.BREAK, picker.id)
""", """        self.events.push(t + self.cfg.break_len, E.BREAK_END, picker.id)
"""),
    ("whsim/sim.py", """        picker = self.pickers[pid]
        if picker.order is not None:
            picker.break_pending = True""", """        picker = self.pickers[pid]
        following = t + self.cfg.break_interval
        if following < self.cfg.horizon:
            self.events.push(following, E.BREAK, pid)
        if picker.order is not None:
            picker.break_pending = True"""),
]

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "work")
    shutil.copytree(os.path.join(DATA, "whsim"), os.path.join(work, "whsim"))
    for rel, old, new in FIXES:
        path = os.path.join(work, rel)
        text = open(path).read()
        assert text.count(old) == 1, (rel, old[:40])
        open(path, "w").write(text.replace(old, new))
    sys.path.insert(0, work)
    cli = importlib.import_module("whsim.cli")
    cfg = lambda name: os.path.join(DATA, "configs", name + ".json")
    for seed in (1, 2):
        summary, lines = cli.run(cfg("small"), seed, trace=True)
        assert lines + [summary] == open(os.path.join(DATA, "reference", "small_seed%d.trace" % seed)).read().splitlines()
    for line in open(os.path.join(DATA, "reference", "summaries.txt")):
        head, want = line.strip().split(": ", 1)
        name, seed = head.split(" seed=")
        assert cli.run(cfg(name), int(seed))[0] == want, head
    summary, _ = cli.run(cfg("large"), 2026)
    f = dict(kv.split("=") for kv in summary.split())
    print(",".join(f[k] for k in ("completed", "late", "rejected", "breaks", "lateness", "checksum")))
