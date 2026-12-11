"""Generator for ss-payload-split. Writes data/ and prints the ground truth."""
import csv, json, os, random, itertools
from datetime import datetime, timedelta
import numpy as np

rng = random.Random(20261208)
N = 52
import shutil; shutil.rmtree("data", ignore_errors=True)
os.makedirs("data", exist_ok=True)

ids = rng.sample(range(1000, 9999), N)
ids = [f"PL-{i}" for i in ids]
true_w = {p: rng.randint(10**11, 9 * 10**12) for p in ids}

# weighings: 1-4 per parcel, the latest one is authoritative
rows = []
base = datetime(2026, 9, 1, 6, 0, 0)
for p in ids:
    k = rng.choice([1, 1, 2, 2, 3, 4])
    times = sorted(rng.sample(range(0, 60 * 24 * 40), k))
    for j, t in enumerate(times):
        ts = base + timedelta(minutes=t)
        if j == k - 1:
            w = true_w[p]
        else:
            w = true_w[p] + rng.choice([-1, 1]) * rng.randint(10**6, 10**10)
        rows.append((p, ts, w, rng.choice(["SC-1", "SC-2", "SC-3"])))
rng.shuffle(rows)
with open("data/weighings.csv", "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["item", "weighed_at", "mass_ug", "scale"])
    for p, ts, w, sc in rows:
        # mixed timestamp formats, all UTC
        if rng.random() < 0.5:
            s = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            s = ts.strftime("%d/%m/%Y %H:%M")
        wr.writerow([p, s, w, sc])

# constraints: union-find with parity
together, apart = [], []
order = ids[:]
rng.shuffle(order)
# 7 tree edges -> 45 components; one component of size 3, others pairs
edges = [(order[0], order[1], "T"), (order[1], order[2], "A"),
         (order[3], order[4], "A"), (order[5], order[6], "T"),
         (order[7], order[8], "A"), (order[9], order[10], "T"),
         (order[11], order[12], "A")]
# redundant but consistent constraint closing a cycle in the triple
redundant = [(order[0], order[2], "A")]
cons = edges + redundant
rng.shuffle(cons)
lines = []
for a, b, t in cons:
    if rng.random() < 0.5:
        a, b = b, a
    if t == "T":
        lines.append(rng.choice([f"{a} and {b} must ride in the same capsule.",
                                 f"Keep {a} with {b} (same capsule)."]))
    else:
        lines.append(rng.choice([f"{a} and {b} must ride in different capsules.",
                                 f"Never put {a} in the same capsule as {b}."]))
with open("data/constraints.txt", "w") as f:
    f.write("# Loading constraints (all apply)\n")
    for l in lines:
        f.write(l + "\n")

# ---- ground truth ----
parent = {p: p for p in ids}
par = {p: 0 for p in ids}
def find(x):
    if parent[x] == x:
        return x, 0
    r, q = find(parent[x])
    parent[x] = r
    par[x] ^= q
    return r, par[x]
for a, b, t in cons:
    ra, pa = find(a); rb, pb = find(b)
    need = 0 if t == "T" else 1
    if ra == rb:
        assert pa ^ pb == need
    else:
        parent[ra] = rb; par[ra] = pa ^ pb ^ need
comps = {}
for p in ids:
    r, q = find(p)
    d, c = comps.get(r, (0, 0))
    comps[r] = (d + (true_w[p] if q == 0 else -true_w[p]), c + (1 if q == 0 else -1))
items = list(comps.values())
M = len(items)
print("components", M)

def enum(its):
    D = np.zeros(1, dtype=np.int64); C = np.zeros(1, dtype=np.int64)
    for d, c in its:
        D = np.concatenate([D + d, D - d]); C = np.concatenate([C + c, C - c])
    return D, C

def best(its, card=True):
    h = len(its) // 2
    L, R = its[:h], its[h:]
    d0, c0 = L[0]
    DL, CL = enum(L[1:]); DL = DL + d0; CL = CL + c0   # first sign fixed (global flip symmetry)
    DR, CR = enum(R)
    if not card:
        CL = CL * 0; CR = CR * 0
    out = None
    # two-pointer style per cardinality class, using sorted arrays and searchsorted
    for c in np.unique(CL):
        a = np.sort(DL[CL == c]); b = np.sort(-DR[CR == -c])  # want a - b' close: a + DR -> a - (-DR)
        if len(b) == 0:
            continue
        pos = np.searchsorted(b, a)
        for off in (0, -1):
            pp = np.clip(pos + off, 0, len(b) - 1)
            v = np.abs(a - b[pp]).min()
            out = v if out is None else min(out, v)
    return int(out)

# sanity: brute force on a small sub-instance
small = items[:16]
bf = None
for signs in itertools.product([1, -1], repeat=16):
    if sum(s * c for s, (d, c) in zip(signs, small)) == 0:
        v = abs(sum(s * d for s, (d, c) in zip(signs, small)))
        bf = v if bf is None else min(bf, v)
assert bf == best(small), (bf, best(small))

ans = best(items)
print("no-cardinality variant", best(items, card=False))
print("ANSWER", ans)
