"""Generator for ss-pick-route. Writes data/ and prints the ground truth."""
import csv, heapq, itertools, json, os, random
from datetime import datetime, timedelta
import numpy as np

rng = random.Random(4417)
W, H = 61, 41
CROSS = {0, 10, 20, 30, 40}
SHIFT = datetime(2026, 11, 3, 6, 0)

coords = [(x, y) for y in range(H) for x in range(W) if y in CROSS or x % 3 == 0]
ids = [f"N{n:04d}" for n in rng.sample(range(1, 10000), len(coords))]
node_at = dict(zip(coords, ids))
pos = {v: k for k, v in node_at.items()}

edges = {}  # (u, v) -> (length, oneway)  stored with u->v orientation for one-way edges
# cross aisles: two-way, horizontal step 2 m (some 3 m where racks are wider)
colw = [rng.choice([2, 2, 2, 3]) for _ in range(W)]
for y in CROSS:
    for x in range(W - 1):
        edges[(node_at[(x, y)], node_at[(x + 1, y)])] = (colw[x], 0)
# pick aisles: vertical, step 1 m; each segment between cross aisles may be one-way
for x in range(0, W, 3):
    for y0 in sorted(CROSS)[:-1]:
        r = rng.random()
        direction = 0 if r > 0.4 else (1 if r < 0.2 else -1)  # +1: up (y increases), -1: down
        for y in range(y0, y0 + 10):
            a, b = node_at[(x, y)], node_at[(x, y + 1)]
            ln = rng.choice([1, 1, 1, 2])
            if direction == 1:
                edges[(a, b)] = (ln, 1)
            elif direction == -1:
                edges[(b, a)] = (ln, 1)
            else:
                edges[(a, b)] = (ln, 0)

# closures with validity windows; only the ones covering SHIFT apply.
# A closure in force at SHIFT is kept only if the aisle network stays strongly connected.
def strongly_connected(closed):
    fw = {}; bw = {}
    for (u, v), (ln, ow) in edges.items():
        if frozenset((u, v)) in closed:
            continue
        fw.setdefault(u, []).append(v); bw.setdefault(v, []).append(u)
        if not ow:
            fw.setdefault(v, []).append(u); bw.setdefault(u, []).append(v)
    for g in (fw, bw):
        seen = {ids[0]}; st = [ids[0]]
        while st:
            x = st.pop()
            for y in g.get(x, []):
                if y not in seen:
                    seen.add(y); st.append(y)
        if len(seen) != len(ids):
            return False
    return True

ekeys = sorted(edges)
closures = []
closed_now = set()
while len(closures) < 26:
    u, v = rng.choice(ekeys)
    kind = rng.choice(["active", "active", "past", "future", "open-ended"])
    if kind == "active":
        s = SHIFT - timedelta(hours=rng.randint(1, 72)); e = SHIFT + timedelta(hours=rng.randint(1, 48))
    elif kind == "past":
        s = SHIFT - timedelta(hours=rng.randint(30, 90)); e = SHIFT - timedelta(minutes=rng.randint(1, 600))
    elif kind == "future":
        s = SHIFT + timedelta(minutes=rng.randint(1, 600)); e = s + timedelta(hours=rng.randint(2, 30))
    else:
        s = SHIFT - timedelta(hours=rng.randint(1, 200)); e = None
    if kind in ("active", "open-ended"):
        trial = closed_now | {frozenset((u, v))}
        if not strongly_connected(trial):
            continue
        closed_now = trial
    closures.append((u, v, s, e))

def graph(use_closures=True, honour_oneway=True):
    closed = set()
    if use_closures:
        for u, v, s, e in closures:
            if s <= SHIFT and (e is None or SHIFT < e):
                closed.add(frozenset((u, v)))
    adj = {n: [] for n in ids}
    for (u, v), (ln, ow) in edges.items():
        if frozenset((u, v)) in closed:
            continue
        adj[u].append((v, ln))
        if not ow or not honour_oneway:
            adj[v].append((u, ln))
    return adj

def dijkstra(adj, s):
    dist = {s: 0}; pq = [(0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist.get(v, 1 << 60):
                dist[v] = nd; heapq.heappush(pq, (nd, v))
    return dist

adj = graph()
d0 = dijkstra(adj, ids[0])
radj = {n: [] for n in ids}
for u in adj:
    for v, w in adj[u]:
        radj[v].append((u, w))
assert len(d0) == len(ids) and len(dijkstra(radj, ids[0])) == len(ids), "not strongly connected"

DOCK_IN = node_at[(0, 0)]
DOCK_OUT = node_at[(60, 40)]

# items
pick_spots = [node_at[(x, y)] for x in range(3, W, 3) for y in range(H) if y not in CROSS]
cats = ["AMBIENT"] * 16 + ["BULKY"] * 2 + ["FRAGILE"] * 2 + ["FROZEN"] * 3 + ["AMBIENT", "FROZEN"]
rng.shuffle(cats)
locs = rng.sample(pick_spots, len(cats) - 1)
locs.append(locs[3])  # two order lines share a location
items = []
for i, (c, l) in enumerate(zip(cats, locs)):
    items.append({"line": f"OL-{rng.randint(100000, 999999)}", "sku": f"SKU-{rng.randint(10000, 99999)}",
                  "category": c, "location": l, "qty": rng.randint(1, 12), "status": "open", "pick_after": []})
# cancel two (one AMBIENT, one FROZEN)
amb = [it for it in items if it["category"] == "AMBIENT"]
fro = [it for it in items if it["category"] == "FROZEN"]
amb[0]["status"] = "cancelled"; fro[0]["status"] = "cancelled"
active = [it for it in items if it["status"] == "open"]
nonfz = [it for it in active if it["category"] != "FROZEN"]
# explicit precedences (non-frozen to non-frozen), plus one that names a cancelled line
amb_open = [it for it in nonfz if it["category"] == "AMBIENT"]
amb_open[2]["pick_after"] = [amb_open[7]["line"]]
amb_open[5]["pick_after"] = [amb_open[1]["line"], amb[0]["line"]]
rng.shuffle(items)
import shutil; shutil.rmtree("data", ignore_errors=True)
os.makedirs("data", exist_ok=True)

with open("data/nodes.csv", "w", newline="") as f:
    wr = csv.writer(f); wr.writerow(["node", "x_m", "y_m"])
    xs = np.cumsum([0] + colw[:-1])
    for n in sorted(ids):
        x, y = pos[n]
        wr.writerow([n, int(xs[x]), y])
with open("data/edges.csv", "w", newline="") as f:
    wr = csv.writer(f); wr.writerow(["from", "to", "length_m", "one_way"])
    rows = [(u, v, ln, "yes" if ow else "no") for (u, v), (ln, ow) in edges.items()]
    rng.shuffle(rows)
    for r_ in rows:
        if r_[3] == "no" and rng.random() < 0.5:
            r_ = (r_[1], r_[0], r_[2], r_[3])
        wr.writerow(r_)
with open("data/closures.txt", "w") as f:
    f.write("# Aisle segment closures. Times are local warehouse time. 'until' is exclusive;\n")
    f.write("# a closure without 'until' stays in force until further notice.\n")
    for u, v, s, e in sorted(closures, key=lambda c: c[2]):
        if rng.random() < 0.5:
            u, v = v, u
        line = f"{s:%Y-%m-%d %H:%M}  segment {u} <-> {v} closed"
        if e is not None:
            line += f" until {e:%Y-%m-%d %H:%M}"
        f.write(line + "\n")
with open("data/orders.json", "w") as f:
    json.dump({"wave": "W-1103-A", "shift_start": f"{SHIFT:%Y-%m-%d %H:%M}",
               "start_node": DOCK_IN, "end_node": DOCK_OUT, "lines": items}, f, indent=1)

# ---------- ground truth ----------
def solve(adj, end_node, nf=None, fz=None):
    act = [it for it in items if it["status"] == "open"]
    if nf is None:
        nf = [it for it in act if it["category"] != "FROZEN"]
        fz = [it for it in act if it["category"] == "FROZEN"]
    dist = {}
    for a in set([DOCK_IN] + [it["location"] for it in nf + fz]):
        dist[a] = dijkstra(adj, a)
    n = len(nf)
    idx = {it["line"]: i for i, it in enumerate(nf)}
    req = [0] * n
    bulky = sum(1 << i for i, it in enumerate(nf) if it["category"] == "BULKY")
    for i, it in enumerate(nf):
        if it["category"] == "FRAGILE":
            req[i] |= bulky
        for p in it["pick_after"]:
            if p in idx:
                req[i] |= 1 << idx[p]
    D = np.array([[dist[a["location"]][b["location"]] for b in nf] for a in nf], dtype=np.int64)
    INF = 1 << 50
    dp = np.full((1 << n, n), INF, dtype=np.int64)
    for j in range(n):
        if req[j] == 0:
            dp[1 << j, j] = dist[DOCK_IN][nf[j]["location"]]
    pc = np.array([bin(m).count("1") for m in range(1 << n)])
    for k in range(2, n + 1):
        Mk = np.nonzero(pc == k)[0]
        for j in range(n):
            M = Mk[(Mk >> j) & 1 == 1]
            M = M[((M ^ (1 << j)) & req[j]) == req[j]]
            prev = M ^ (1 << j)
            dp[M, j] = (dp[prev] + D[:, j][None, :]).min(axis=1)
    full = dp[(1 << n) - 1]
    best = INF
    for perm in itertools.permutations(fz):
        if perm:
            tail = sum(dist[perm[t]["location"]][perm[t + 1]["location"]] for t in range(len(perm) - 1))
            tail += dist[perm[-1]["location"]][end_node]
        for i in range(n):
            if perm:
                v = int(full[i]) + dist[nf[i]["location"]][perm[0]["location"]] + tail
            else:
                v = int(full[i]) + dist[nf[i]["location"]][end_node]
            best = min(best, v)
    # brute force over every order (only for small instances)
    bf = None
    if n + len(fz) <= 9:
        for order in itertools.permutations(range(n)):
            seen = 0; ok = True
            for j in order:
                if req[j] & ~seen:
                    ok = False; break
                seen |= 1 << j
            if not ok:
                continue
            for perm in itertools.permutations(fz):
                route = [DOCK_IN] + [nf[j]["location"] for j in order] + [it["location"] for it in perm] + [end_node]
                c = sum(dist[a][b] if a in dist else dijkstra(adj, a)[b] for a, b in zip(route, route[1:]))
                bf = c if bf is None else min(bf, c)
    return best, bf

act = [it for it in items if it["status"] == "open"]
nf_all = [it for it in act if it["category"] != "FROZEN"]
fz_all = [it for it in act if it["category"] == "FROZEN"]
for trial in range(3):
    r = random.Random(trial)
    sub = r.sample(nf_all, 6)
    sfz = r.sample(fz_all, 2)
    dpv, bfv = solve(adj, DOCK_OUT, sub, sfz)
    assert dpv == bfv, (dpv, bfv)
    print("reduced instance check", trial, dpv, bfv)

ans = solve(adj, DOCK_OUT)[0]
print("variant: ignore closures", solve(graph(use_closures=False), DOCK_OUT)[0])
print("variant: ignore one-way", solve(graph(honour_oneway=False), DOCK_OUT)[0])
print("variant: return to start", solve(adj, DOCK_IN)[0])
print("ANSWER", ans)
