"""Reference solution for ss-payload-split: reads data/ only."""
import re
from collections import defaultdict, deque
from datetime import datetime
import numpy as np
import pandas as pd

df = pd.read_csv("data/weighings.csv", dtype=str)
def parse(s):
    s = s.strip()
    if "/" in s:
        return datetime.strptime(s, "%d/%m/%Y %H:%M")
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
df["t"] = df["weighed_at"].map(parse)
df["m"] = df["mass_ug"].astype("int64")
mass = df.sort_values("t").groupby("item")["m"].last().to_dict()
items = sorted(mass)
assert len(items) == 52, len(items)

adj = defaultdict(list)
for line in open("data/constraints.txt"):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    a, b = re.findall(r"PL-\d+", line)
    rel = 1 if ("different" in line or "Never" in line) else 0
    adj[a].append((b, rel)); adj[b].append((a, rel))

side = {}
groups = []
for s in items:
    if s in side:
        continue
    side[s] = 0
    q = deque([s]); d = c = 0
    while q:
        u = q.popleft()
        d += mass[u] if side[u] == 0 else -mass[u]
        c += 1 if side[u] == 0 else -1
        for v, r in adj[u]:
            if v in side:
                assert side[v] == side[u] ^ r, "inconsistent constraints"
            else:
                side[v] = side[u] ^ r; q.append(v)
    groups.append((d, c))
print("groups:", len(groups))

def sums(gs):
    D = np.zeros(1, np.int64); C = np.zeros(1, np.int16)
    for d, c in gs:
        D = np.concatenate([D + d, D - d]); C = np.concatenate([C + c, C - c])
    return D, C

h = len(groups) // 2
D1, C1 = sums(groups[:h])
D2, C2 = sums(groups[h:])
best = None
o2 = np.lexsort((D2, C2)); D2 = D2[o2]; C2 = C2[o2]
for c in np.unique(C1):
    lo, hi = np.searchsorted(C2, -c, "left"), np.searchsorted(C2, -c, "right")
    if lo == hi:
        continue
    seg = D2[lo:hi]
    x = -D1[C1 == c]                      # want D2 as close as possible to -D1
    i = np.searchsorted(seg, x)
    for j in (np.clip(i, 0, len(seg) - 1), np.clip(i - 1, 0, len(seg) - 1)):
        v = int(np.abs(seg[j] - x).min())
        best = v if best is None else min(best, v)
print(best)
