"""Probes: fixed Brook programs whose output is reported.

``run_probes()`` imports brook afresh on every call (it drops any ``brook``
modules already in ``sys.modules``), runs every program below with
``brook.driver.run_source`` (default limits, folding on) and returns
``{probe name: output}``, where the output is the program's output lines
joined with ``" | "``.  A probe whose run raises a Python exception is
reported as ``"ERROR: <exception type>: <message>"``.  Running this file
prints one ``name = value`` line per probe.
"""

import importlib
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PROGRAMS = {}

PROGRAMS["words"] = r'''
# Tokenise a line of text and build initials.
let raw = "  \u{48}ello   \u{57}orld \t from  Brook\n";
let words = split(raw);
print(len(words), words);
let cells = split("7,,42,x", ",");
print(len(cells), join(cells, "+"));
let initials = "";
for w in words {
    initials = initials + w[0];
}
print(initials, lower(initials), ord(initials[1]));
'''

PROGRAMS["arith"] = r'''
let base = 3;
let neg = -7;
print(2 ** 3 ** 2, -2 ** 2, (-2) ** 2);
print(base ** -2, 10 ** -3, 4 ** 0.5);
print(-7 // 2, 7 // -2, -7 % 3, 7 % -3);
print(neg // 2, neg % 3, neg // -2);
print(0.1 + 0.2, 1 / 3, 2 / 3 * 3);
'''

PROGRAMS["ledger"] = r'''
let balances = {"ann": 120, "bob": 75, "cy": 0};
let lookups = 0;
fn who(name) {
    lookups += 1;
    return name;
}
let moves = [["ann", "bob", 30], ["bob", "cy", 45.5], ["cy", "ann", 10.25]];
for m in moves {
    balances[who(m[0])] -= m[2];
    balances[who(m[1])] += m[2];
}
print(lookups, balances);
let expected = {"cy": 35.25, "bob": 59.5, "ann": 100.25};
print(balances == expected, balances != expected);
let fees = {"ann": 1.005, "bob": 2.675, "cy": 0.125};
for k in keys(fees) {
    print(format("{:<4}|{:>7.2f}|{:.1f}", k, balances[k] + fees[k], fees[k]));
}
'''

PROGRAMS["queue"] = r'''
let queue = [3, 8, 5];
let seen = 0;
let total = 0;
for job in queue {
    seen += 1;
    if job % 2 == 0 {
        push(queue, job // 2);
        continue;
    }
    total += job;
}
print(seen, total, len(queue), queue);
'''

PROGRAMS["depth"] = r'''
fn depth(n) { if n == 0 { return 0; } return 1 + depth(n - 1); }
fn chain(n, acc) {
    if n == 0 { return acc; }
    push(acc, n);
    return chain(n - 1, acc);
}
print(depth(150));
print(depth(198));
print(len(chain(198, [])));
print(depth(199));
print("unreachable");
'''

PROGRAMS["closures"] = r'''
fn counters(names) {
    let made = {};
    for n in names {
        let count = 0;
        if n == "skip" { continue; }
        made[n] = fn (step) { count += step; return n + ":" + str(count); };
    }
    return made;
}
let cs = counters(["a", "skip", "b"]);
print(cs["a"](2), cs["b"](5), cs["a"](3));
let squares = [];
for i in range(5) {
    if i == 2 { continue; }
    push(squares, fn () { return i * i; });
}
let out = "";
for f in squares { out = out + str(f()) + ";"; }
print(len(squares), out);
'''

PROGRAMS["literals"] = r'''
fn describe(v) {
    if v == true { return "yes"; }
    if v == 1 { return "one"; }
    if v == 0.5 { return "half"; }
    return type(v);
}
print(describe(true), describe(1), describe(1.0), describe(0.5), describe(false));
let row = [1, 1.0, true, 0, 0.0, false, nil];
print(row, len(row));
print(1 == 1.0, true == 1, [0] == [0.0], 0.0 == false);
'''

PROGRAMS["rounding"] = r'''
let scores = [2.5, 3.5, -2.5, 1.005, 2.675, 0.125];
let whole = [];
for s in scores { push(whole, round(s)); }
print(whole);
print(round(1.005, 2), round(2.675, 2), round(0.125, 2), round(-0.125, 2));
for s in scores {
    print(format("[{:>6.2f}] [{:^7}] [{:5}]", s, round(s, 1), s * 2));
}
let mean = sum(scores) / len(scores);
print(mean, format("{:.3f}", mean));
'''

PROGRAMS["assign"] = r'''
let log = "";
fn note(s) {
    log = log + s;
    return len(log);
}
print(note("a"), note("bc"));
fn helper() { return 1; }
helper = fn () { return 2; };
print(helper(), log);
'''

PROGRAMS["grid"] = r'''
fn zeros(rows, cols) {
    let grid = [];
    for r in range(rows) {
        let row = [];
        for c in range(cols) { push(row, 0); }
        push(grid, row);
    }
    return grid;
}
let g = zeros(3, 4);
let hits = 0;
fn col(c) { hits += 1; return c; }
for r in range(3) {
    for c in range(4) {
        g[r][col(c)] += r * 4 + c;
    }
}
print(hits, g[2], g[1][-1]);
let flat = [];
for row in g { flat = flat + row[1:3]; }
print(flat, sum(flat));
'''

PROGRAMS["inventory"] = r'''
let text = "bolt 12\n  nut 40\nwasher   7\nbolt 3\n\nnut -5";
let stock = {};
for line in split(text, "\n") {
    let parts = split(line);
    if len(parts) != 2 { continue; }
    let name = parts[0];
    let qty = int(parts[1]);
    if contains(stock, name) { stock[name] += qty; } else { stock[name] = qty; }
}
print(stock);
let target = {"washer": 7, "nut": 35, "bolt": 15};
print(stock == target, keys(stock) == keys(target));
let todo = keys(stock);
for name in todo {
    if stock[name] > 10 { push(todo, upper(name)); }
}
print(todo);
let lots = [];
for name in keys(stock) {
    push(lots, format("{}={:03}", name, stock[name] // -4));
}
print(join(lots, " "), -15 // 4, 15 % -4);
'''


def _fresh():
    for name in [m for m in sys.modules if m == "brook" or m.startswith("brook.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    return importlib.import_module("brook.driver")


def run_probes():
    driver = _fresh()
    results = {}
    for name, source in PROGRAMS.items():
        try:
            results[name] = " | ".join(driver.run_source(source))
        except Exception as exc:  # reported, not raised: one probe must not hide the others
            results[name] = f"ERROR: {type(exc).__name__}: {exc}"
    return results


if __name__ == "__main__":
    for key, value in run_probes().items():
        print(f"{key} = {value}")
