"""Reference solution for ss-supply-flow: reads data/ only."""
import csv, glob, heapq, json, re
from datetime import date, datetime

PLAN = date(2026, 5, 4)
WEEK = "2026-W19"
PENALTY = 9000

sites = {r["site"]: r for r in csv.DictReader(open("data/sites.csv"))}
plants = [s for s, r in sites.items() if r["kind"] == "plant" and r["status"] == "active"]
dcs = [s for s, r in sites.items() if r["kind"] == "dc"]
live_dc = {s for s in dcs if sites[s]["status"] == "active"}
stores = [s for s, r in sites.items() if r["kind"] == "store"]

lanes = {}
for r in csv.DictReader(open("data/lanes.csv")):
    cap = r["weekly_capacity_cases"].strip()
    lanes[(r["from"], r["to"])] = [int(r["cost_cents_per_case"]), int(cap) if cap else None]

# ---- demand ----
demand = {}
for s in stores:
    fc = json.load(open(f"data/forecasts/{s}.json"))
    assert fc["store"] == s
    finals = [x for x in fc["forecasts"] if x["week"] == WEEK and x["status"] == "final"]
    if sites[s]["status"] != "open" or not finals:
        demand[s] = 0
    else:
        demand[s] = max(finals, key=lambda x: datetime.fromisoformat(x["issued"]))["units"]

# ---- notices ----
pat = {
    "RATE": [r"With effect from (\S+), the rate on lane (\S+) -> (\S+) is (\d+) cents per case\.",
             r"Lane (\S+) -> (\S+): new rate (\d+) cents/case, effective (\S+)\."],
    "CAP": [r"From (\S+) lane (\S+) -> (\S+) may carry at most (\d+) cases per week\.",
            r"Capacity of lane (\S+) -> (\S+) set to (\d+) cases/week, effective (\S+)\."],
    "THRU": [r"From (\S+) distribution centre (\S+) can handle at most (\d+) cases per week in total\.",
             r"(\S+) weekly throughput limit becomes (\d+) cases, effective (\S+)\."],
}
notes = []
withdrawn = set()
for path in glob.glob("data/notices/*.txt"):
    txt = open(path).read()
    nid = re.search(r"^Notice: (N-\d+)", txt, re.M).group(1)
    body = txt.split("\n\n", 1)[1].strip()
    num = int(nid[2:])
    m = re.match(r"Notice (N-\d+) is withdrawn", body)
    if m:
        withdrawn.add(m.group(1)); continue
    m = re.match(r"Lane (\S+) -> (\S+) is suspended from (\S+) until (?:further notice|(\S+) \(service resumes)", body)
    if m:
        a, b, e, u = m.groups()
        notes.append(dict(id=nid, num=num, kind="SUSPEND", key=(a, b), eff=date.fromisoformat(e),
                          until=date.fromisoformat(u) if u else None))
        continue
    done = False
    for kind, (p1, p2) in pat.items():
        m = re.fullmatch(p1, body)
        if m:
            g = m.groups()
            eff, rest = date.fromisoformat(g[0]), g[1:]
        else:
            m = re.fullmatch(p2, body)
            if not m:
                continue
            g = m.groups()
            eff, rest = date.fromisoformat(g[-1]), g[:-1]
        if kind == "THRU":
            key, val = rest[0], int(rest[1])
        else:
            key, val = (rest[0], rest[1]), int(rest[2])
        notes.append(dict(id=nid, num=num, kind=kind, key=key, eff=eff, val=val))
        done = True
        break
    assert done, f"unparsed notice {path}: {body}"

inforce = [n for n in notes if n["id"] not in withdrawn and n["eff"] <= PLAN]
thru = {d: int(sites[d]["weekly_throughput_cases"]) for d in dcs}
best = {}
for n in inforce:
    if n["kind"] in ("RATE", "CAP", "THRU"):
        k = (n["kind"], n["key"])
        if k not in best or (n["eff"], n["num"]) > (best[k]["eff"], best[k]["num"]):
            best[k] = n
for (kind, key), n in best.items():
    if kind == "RATE":
        lanes[key][0] = n["val"]
    elif kind == "CAP":
        lanes[key][1] = n["val"]
    else:
        thru[key] = n["val"]
suspended = {n["key"] for n in inforce if n["kind"] == "SUSPEND" and (n["until"] is None or n["until"] > PLAN)}

# ---- network: source -> plants -> (dc_in -> dc_out) -> stores -> sink, plus a shortfall arc ----
idx = {}
def nid_(x):
    if x not in idx:
        idx[x] = len(idx)
    return idx[x]
to, cap, cost, head, nxt = [], [], [], [], []
def arc(u, v, c, w):
    u, v = nid_(u), nid_(v)
    for a, b, cc, ww in ((u, v, c, w), (v, u, 0, -w)):
        to.append(b); cap.append(cc); cost.append(ww)
        while len(head) <= a:
            head.append([])
        head[a].append(len(to) - 1)
UNL = 10**9
need = sum(demand.values())
for p in plants:
    arc("S", p, int(sites[p]["weekly_output_cases"]), int(sites[p]["production_cost_cents"]))
for d in live_dc:
    arc(("in", d), ("out", d), thru[d], 0)
for s in stores:
    if demand[s]:
        arc(s, "T", demand[s], 0)
        arc("S", s, demand[s], PENALTY)        # shortfall: undelivered cases cost the penalty
first_lane_arc = len(to)
for (a, b), (c, k) in lanes.items():
    if (a, b) in suspended:
        continue
    if (a in dcs and a not in live_dc) or (b in dcs and b not in live_dc):
        continue
    u = ("out", a) if a in dcs else a
    v = ("in", b) if b in dcs else b
    arc(u, v, UNL if k is None else k, c)
N = len(idx)
while len(head) < N:
    head.append([])
src, snk = idx["S"], idx["T"]

pot = [0] * N
# initial potentials: Bellman-Ford over arcs with capacity (costs are non-negative anyway)
flow = 0
INF = float("inf")
while flow < need:
    dist = [INF] * N; via = [-1] * N
    dist[src] = 0
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d != dist[u]:
            continue
        for e in head[u]:
            if cap[e] > 0:
                v = to[e]
                nd = d + cost[e] + pot[u] - pot[v]
                if nd < dist[v]:
                    dist[v] = nd; via[v] = e; heapq.heappush(pq, (nd, v))
    assert dist[snk] < INF, "demand cannot be routed"
    for v in range(N):
        if dist[v] < INF:
            pot[v] += dist[v]
    push = need - flow
    v = snk
    while v != src:
        e = via[v]; push = min(push, cap[e]); v = to[e ^ 1]
    v = snk
    while v != src:
        e = via[v]; cap[e] -= push; cap[e ^ 1] += push; v = to[e ^ 1]
    flow += push

total = sum(cap[e ^ 1] * cost[e] for e in range(0, len(to), 2))
print("demand", need, "flow", flow)
print(total)
