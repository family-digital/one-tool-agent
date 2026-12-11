"""Generator for ss-supply-flow. Writes data/ and prints the ground truth.

The optimum is computed with successive shortest paths and then certified: with the final
node potentials every residual arc has a non-negative reduced cost, which proves the flow is a
minimum-cost flow (no negative cycle in the residual network).
"""
import csv, heapq, json, os, random
from datetime import datetime, timedelta, timezone, date

rng = random.Random(51907)
PLAN = date(2026, 5, 4)          # Monday of ISO week 2026-W19
PENALTY = 9000                   # cents per unit of unmet demand
import shutil; shutil.rmtree("data", ignore_errors=True)
os.makedirs("data/forecasts", exist_ok=True)
os.makedirs("data/notices", exist_ok=True)

def code(prefix, n, used):
    while True:
        c = f"{prefix}{rng.randint(10**(n-1), 10**n - 1)}"
        if c not in used:
            used.add(c); return c

used = set()
regions = ["NORTH", "SOUTH", "EAST", "WEST", "CENTRAL"]
plants = [code("PL", 2, used) for _ in range(8)]
dcs = [code("DC", 3, used) for _ in range(20)]
stores = [code("ST", 4, used) for _ in range(600)]
loc = {s: (rng.uniform(0, 1000), rng.uniform(0, 1000)) for s in plants + dcs + stores}

def dist(a, b):
    return ((loc[a][0] - loc[b][0]) ** 2 + (loc[a][1] - loc[b][1]) ** 2) ** 0.5

plant_out = {p: rng.randint(3500, 7000) for p in plants}
plant_cost = {p: rng.randint(180, 320) for p in plants}
dc_thru = {d: rng.randint(1800, 4200) for d in dcs}
dc_status = {d: "active" for d in dcs}
for d in rng.sample(dcs, 2):
    dc_status[d] = "decommissioned"
store_status = {s: "open" for s in stores}
for s in rng.sample(stores, 9):
    store_status[s] = "closed"

lanes = {}  # (a, b) -> [cost, cap or None]
for p in plants:
    for d in dcs:
        if rng.random() < 0.7:
            lanes[(p, d)] = [int(40 + dist(p, d) * 0.55), rng.choice([None, None, rng.randint(600, 2500)])]
for d in dcs:
    for e in rng.sample([x for x in dcs if x != d], 3):
        lanes[(d, e)] = [int(25 + dist(d, e) * 0.35), rng.choice([None, rng.randint(300, 1200)])]
for s in stores:
    near = sorted(dcs, key=lambda d: dist(d, s))[:6]
    for d in rng.sample(near, rng.randint(2, 4)):
        lanes[(d, s)] = [int(30 + dist(d, s) * 0.9), rng.choice([None, None, None, rng.randint(40, 160)])]
    if rng.random() < 0.06:
        p = min(plants, key=lambda p: dist(p, s))
        lanes[(p, s)] = [int(60 + dist(p, s) * 1.1), rng.randint(30, 120)]

# ---------- forecasts ----------
def iso(dt):
    return dt.isoformat(timespec="seconds")

demand_true = {}
demand_naive = {}
for s in stores:
    weeks = []
    for wk in ["2026-W18", "2026-W19", "2026-W20"]:
        base = rng.randint(25, 110)
        n = rng.choice([1, 2, 2, 3, 3, 4])
        t0 = datetime(2026, 4, 1, 8, 0, tzinfo=timezone.utc) + timedelta(hours=rng.randint(0, 400))
        revs = []
        t = t0
        for r in range(1, n + 1):
            t = t + timedelta(minutes=rng.randint(30, 3000))
            status = rng.choices(["final", "draft", "withdrawn"], [0.7, 0.18, 0.12])[0]
            revs.append({"revision": r, "issued_utc_instant": t, "units": max(0, base + rng.randint(-20, 20)), "status": status})
        if wk == "2026-W19" and s in stores[:3]:
            for rv in revs:
                rv["status"] = rng.choice(["draft", "withdrawn"])
        # a later-numbered revision may carry an earlier instant written in another zone
        if n >= 2 and rng.random() < 0.3:
            a, b = revs[-1], revs[-2]
            a["issued_utc_instant"], b["issued_utc_instant"] = b["issued_utc_instant"], a["issued_utc_instant"]
        out = []
        for rv in revs:
            tz = timezone(timedelta(hours=rng.choice([-7, -5, 0, 0, 1, 2, 5.5, 9])))
            out.append({"week": wk, "revision": rv["revision"], "issued": iso(rv["issued_utc_instant"].astimezone(tz)),
                        "units": rv["units"], "status": rv["status"]})
        weeks.extend(out)
        if wk == "2026-W19":
            finals = [rv for rv in revs if rv["status"] == "final"]
            demand_true[s] = max(finals, key=lambda rv: rv["issued_utc_instant"])["units"] if finals else 0
            demand_naive[s] = max(revs, key=lambda rv: rv["revision"])["units"]
    rng.shuffle(weeks)
    with open(f"data/forecasts/{s}.json", "w") as f:
        json.dump({"store": s, "unit": "cases", "forecasts": weeks}, f, indent=1)
for s in stores:
    if store_status[s] == "closed":
        demand_true[s] = 0

# ---------- notices ----------
notices = []
nid = iter(rng.sample(range(1000, 9999), 200))
lane_keys = sorted(lanes)
def eff_date():
    return PLAN + timedelta(days=rng.choice([-40, -20, -9, -3, -1, 0, 0, 1, 3, 12]))
for _ in range(32):
    a, b = rng.choice(lane_keys)
    notices.append({"id": f"N-{next(nid)}", "type": "RATE", "lane": (a, b), "eff": eff_date(),
                    "value": max(10, int(lanes[(a, b)][0] * rng.uniform(0.6, 1.7)))})
for _ in range(24):
    a, b = rng.choice(lane_keys)
    e = eff_date()
    until = rng.choice([None, None, e + timedelta(days=rng.randint(1, 20))])
    notices.append({"id": f"N-{next(nid)}", "type": "SUSPEND", "lane": (a, b), "eff": e, "until": until})
for _ in range(16):
    a, b = rng.choice(lane_keys)
    notices.append({"id": f"N-{next(nid)}", "type": "CAP", "lane": (a, b), "eff": eff_date(), "value": rng.randint(20, 400)})
for _ in range(10):
    d = rng.choice(dcs)
    notices.append({"id": f"N-{next(nid)}", "type": "THRU", "dc": d, "eff": eff_date(), "value": rng.randint(900, 3000)})
# cut every lane into two specific stores, to force shortfall
for s in rng.sample([x for x in stores[3:] if store_status[x] == "open"], 2):
    for (a, b) in lane_keys:
        if b == s:
            notices.append({"id": f"N-{next(nid)}", "type": "SUSPEND", "lane": (a, b), "eff": PLAN - timedelta(days=2), "until": None})
withdrawn_targets = rng.sample(notices, 10)
for t in withdrawn_targets:
    notices.append({"id": f"N-{next(nid)}", "type": "WITHDRAW", "target": t["id"], "eff": PLAN - timedelta(days=rng.randint(0, 30))})
withdrawn = {n["target"] for n in notices if n["type"] == "WITHDRAW"}

PHR = {
    "RATE": ["With effect from {eff}, the rate on lane {a} -> {b} is {v} cents per case.",
             "Lane {a} -> {b}: new rate {v} cents/case, effective {eff}."],
    "CAP": ["From {eff} lane {a} -> {b} may carry at most {v} cases per week.",
            "Capacity of lane {a} -> {b} set to {v} cases/week, effective {eff}."],
    "THRU": ["From {eff} distribution centre {d} can handle at most {v} cases per week in total.",
             "{d} weekly throughput limit becomes {v} cases, effective {eff}."],
}
by_id = {n["id"]: n for n in notices}
for n in notices:
    if n["type"] != "WITHDRAW":
        n["issued"] = datetime.combine(n["eff"] - timedelta(days=rng.randint(1, 10)), datetime.min.time()) + timedelta(hours=rng.randint(7, 18))
for n in notices:
    if n["type"] == "WITHDRAW":
        n["issued"] = by_id[n["target"]]["issued"] + timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 5))
for n in notices:
    issued = n["issued"]
    body = ""
    if n["type"] in PHR:
        tmpl = rng.choice(PHR[n["type"]])
        if n["type"] == "THRU":
            body = tmpl.format(eff=n["eff"].isoformat(), d=n["dc"], v=n["value"])
        else:
            body = tmpl.format(eff=n["eff"].isoformat(), a=n["lane"][0], b=n["lane"][1], v=n["value"])
    elif n["type"] == "SUSPEND":
        a, b = n["lane"]
        if n["until"] is None:
            body = f"Lane {a} -> {b} is suspended from {n['eff'].isoformat()} until further notice."
        else:
            body = f"Lane {a} -> {b} is suspended from {n['eff'].isoformat()} until {n['until'].isoformat()} (service resumes that day)."
    else:
        body = f"Notice {n['target']} is withdrawn and must be disregarded."
    n["text"] = f"Notice: {n['id']}\nIssued: {issued:%Y-%m-%d %H:%M}\nFrom: network planning\n\n{body}\n"
order = list(notices)
rng.shuffle(order)
for k, n in enumerate(order):
    with open(f"data/notices/{n['id']}.txt", "w") as f:
        f.write(n["text"])

# ---------- static files ----------
with open("data/sites.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["site", "kind", "region", "status", "weekly_output_cases", "production_cost_cents", "weekly_throughput_cases"])
    allsites = [(p, "plant") for p in plants] + [(d, "dc") for d in dcs] + [(s, "store") for s in stores]
    rng.shuffle(allsites)
    for s, k in allsites:
        if k == "plant":
            w.writerow([s, k, rng.choice(regions), "active", plant_out[s], plant_cost[s], ""])
        elif k == "dc":
            w.writerow([s, k, rng.choice(regions), dc_status[s], "", "", dc_thru[s]])
        else:
            w.writerow([s, k, rng.choice(regions), store_status[s], "", "", ""])
with open("data/lanes.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["from", "to", "cost_cents_per_case", "weekly_capacity_cases"])
    lk = list(lane_keys); rng.shuffle(lk)
    for a, b in lk:
        c, cap = lanes[(a, b)]
        w.writerow([a, b, c, "" if cap is None else cap])

# ---------- model ----------
def effective(apply_notices=True, use_withdraw=True):
    L = {k: list(v) for k, v in lanes.items()}
    thru = dict(dc_thru)
    if not apply_notices:
        return L, thru, set()
    live = [n for n in notices if n["type"] != "WITHDRAW" and n["eff"] <= PLAN
            and not (use_withdraw and n["id"] in withdrawn)]
    def latest(ns):
        return max(ns, key=lambda n: (n["eff"], int(n["id"][2:])))
    for typ, idx in (("RATE", 0), ("CAP", 1)):
        groups = {}
        for n in live:
            if n["type"] == typ:
                groups.setdefault(n["lane"], []).append(n)
        for lane, ns in groups.items():
            L[lane][idx] = latest(ns)["value"]
    groups = {}
    for n in live:
        if n["type"] == "THRU":
            groups.setdefault(n["dc"], []).append(n)
    for d, ns in groups.items():
        thru[d] = latest(ns)["value"]
    susp = {n["lane"] for n in live if n["type"] == "SUSPEND" and (n["until"] is None or PLAN < n["until"])}
    return L, thru, susp

class MCF:
    def __init__(self, n):
        self.n = n; self.g = [[] for _ in range(n)]
    def add(self, u, v, cap, cost):
        self.g[u].append([v, cap, cost, len(self.g[v])])
        self.g[v].append([u, 0, -cost, len(self.g[u]) - 1])
    def run(self, s, t, need):
        n = self.n; pot = [0] * n; flow = cost = 0
        INF = float("inf")
        while flow < need:
            dist = [INF] * n; dist[s] = 0; prev = [None] * n
            pq = [(0, s)]
            while pq:
                d, u = heapq.heappop(pq)
                if d > dist[u]:
                    continue
                for i, (v, cap, c, r) in enumerate(self.g[u]):
                    if cap > 0:
                        nd = d + c + pot[u] - pot[v]
                        if nd < dist[v]:
                            dist[v] = nd; prev[v] = (u, i); heapq.heappush(pq, (nd, v))
            if dist[t] == INF:
                break
            for v in range(n):
                if dist[v] < INF:
                    pot[v] += dist[v]
            f = need - flow; v = t
            while v != s:
                u, i = prev[v]; f = min(f, self.g[u][i][1]); v = u
            v = t
            while v != s:
                u, i = prev[v]; e = self.g[u][i]; e[1] -= f; self.g[v][e[3]][1] += f; v = u
            flow += f; cost += f * (pot[t] - pot[s])
        return flow, cost, pot

def solve(demand, apply_notices=True, use_withdraw=True, node_caps=True):
    L, thru, susp = effective(apply_notices, use_withdraw)
    names = ["SRC", "SINK", "SHORT"]
    for p in plants:
        names.append(p)
    for d in dcs:
        names += [d + "/in", d + "/out"]
    for s in stores:
        names.append(s)
    ix = {x: i for i, x in enumerate(names)}
    m = MCF(len(names))
    total = sum(demand[s] for s in stores)
    for p in plants:
        m.add(ix["SRC"], ix[p], plant_out[p], plant_cost[p])
    m.add(ix["SRC"], ix["SHORT"], total, 0)
    BIG = 10**9
    for d in dcs:
        if dc_status[d] == "active":
            m.add(ix[d + "/in"], ix[d + "/out"], thru[d] if node_caps else BIG, 0)
    for s in stores:
        m.add(ix["SHORT"], ix[s], demand[s], PENALTY)
        m.add(ix[s], ix["SINK"], demand[s], 0)
    def node(x, side):
        if x in dc_status:
            return ix[x + "/" + side]
        return ix[x]
    for (a, b), (c, cap) in L.items():
        if (a, b) in susp:
            continue
        if (a in dc_status and dc_status[a] != "active") or (b in dc_status and dc_status[b] != "active"):
            continue
        if b in plant_out or a in stores:
            continue
        m.add(node(a, "out"), node(b, "in"), BIG if cap is None else cap, c)
    flow, cost, pot = m.run(ix["SRC"], ix["SINK"], total)
    assert flow == total
    # certificate: reduced costs of all residual arcs non-negative under the final potentials
    # (potentials are valid for nodes reached in the last search; recompute with Bellman-Ford)
    INF = float("inf")
    d = [0] * m.n
    for it in range(m.n + 1):
        changed = False
        for u in range(m.n):
            for v, cap, c, r in m.g[u]:
                if cap > 0 and d[u] + c < d[v]:
                    d[v] = d[u] + c; changed = True
        if not changed:
            break
    assert not changed, "negative cycle in residual network: flow not optimal"
    short = sum(e[1] for e in m.g[ix["SHORT"]] if e[0] == ix["SRC"])
    print("   shortfall units", short, "cost", cost)
    return cost

ans = solve(demand_true)
print("total demand", sum(demand_true.values()), "total plant output", sum(plant_out.values()))
print("variant: latest revision number, all statuses", solve(demand_naive))
print("variant: notices ignored", solve(demand_true, apply_notices=False))
print("variant: withdrawals ignored", solve(demand_true, use_withdraw=False))
print("variant: no DC throughput limit", solve(demand_true, node_caps=False))
print("ANSWER", ans)
