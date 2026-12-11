"""Reference solution for ss-pick-route: reads data/ only."""
import csv, heapq, itertools, json, re
from datetime import datetime
import numpy as np

orders = json.load(open("data/orders.json"))
shift = datetime.strptime(orders["shift_start"], "%Y-%m-%d %H:%M")

closed = set()
for line in open("data/closures.txt"):
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    m = re.match(r"(\S+ \S+)\s+segment (\S+) <-> (\S+) closed(?: until (\S+ \S+))?$", line)
    assert m, line
    start = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
    end = datetime.strptime(m.group(4), "%Y-%m-%d %H:%M") if m.group(4) else None
    if start <= shift and (end is None or shift < end):
        closed.add(frozenset((m.group(2), m.group(3))))

adj = {}
with open("data/edges.csv") as f:
    for r in csv.DictReader(f):
        u, v, w = r["from"], r["to"], int(r["length_m"])
        if frozenset((u, v)) in closed:
            continue
        adj.setdefault(u, []).append((v, w))
        if r["one_way"] == "no":
            adj.setdefault(v, []).append((u, w))

def sssp(s):
    dist = {s: 0}; pq = [(0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if d != dist[u]:
            continue
        for v, w in adj.get(u, ()):
            if d + w < dist.get(v, float("inf")):
                dist[v] = d + w; heapq.heappush(pq, (d + w, v))
    return dist

lines = [l for l in orders["lines"] if l["status"] == "open"]
frozen = [l for l in lines if l["category"] == "FROZEN"]
rest = [l for l in lines if l["category"] != "FROZEN"]
S, E = orders["start_node"], orders["end_node"]
dist = {p: sssp(p) for p in {S} | {l["location"] for l in lines}}

n = len(rest)
pos = {l["line"]: i for i, l in enumerate(rest)}
need = [0] * n
bulky_mask = 0
for i, l in enumerate(rest):
    if l["category"] == "BULKY":
        bulky_mask |= 1 << i
for i, l in enumerate(rest):
    if l["category"] == "FRAGILE":
        need[i] |= bulky_mask
    for p in l["pick_after"]:
        if p in pos:
            need[i] |= 1 << pos[p]
        else:
            assert any(x["line"] == p for x in orders["lines"]), p   # names a cancelled line
for l in frozen:
    assert not l["pick_after"] or all(p in {x["line"] for x in orders["lines"] if x["status"] != "open"} | set(pos) for p in l["pick_after"])

D = np.array([[dist[a["location"]][b["location"]] for b in rest] for a in rest], dtype=np.float64)
dp = np.full((1 << n, n), np.inf)
for j in range(n):
    if need[j] == 0:
        dp[1 << j, j] = dist[S][rest[j]["location"]]
for mask in range(1, 1 << n):
    row = dp[mask]
    if not np.isfinite(row).any():
        continue
    reach = (row[:, None] + D).min(axis=0)       # best cost to stand at j next, from this mask
    for j in range(n):
        if mask >> j & 1 or (need[j] & mask) != need[j]:
            continue
        nm = mask | 1 << j
        if reach[j] < dp[nm, j]:
            dp[nm, j] = reach[j]
end_rows = dp[(1 << n) - 1]

best = float("inf")
for order in itertools.permutations(frozen):
    locs = [l["location"] for l in order]
    tail = sum(dist[a][b] for a, b in zip(locs, locs[1:])) + dist[locs[-1]][E]
    for i in range(n):
        best = min(best, end_rows[i] + dist[rest[i]["location"]][locs[0]] + tail)
print(int(best))
