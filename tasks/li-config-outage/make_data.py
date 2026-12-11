#!/usr/bin/env python3
"""Write data/ for li-config-outage from scratch, next to this file.

Deterministic (fixed seeds, no wall clock). The ground truth comes from the simulation state and is printed as the last
line (one JSON object); the line before it holds the answers of the main wrong paths.
"""
import hashlib
import io
import json
import math
import os
import random
import shutil
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(171126)


def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def T(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f") if "." in s else datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


DAY = datetime(2026, 11, 17)
W0, W1 = DAY + timedelta(hours=10), DAY + timedelta(hours=19)
BERLIN = timedelta(hours=1)  # CET in November
EPOCH = datetime(1970, 1, 1)

# ----------------------------------------------------------------------------------------------------------------
# Hosts: service, clock offset (host clock minus true time, seconds), time zone
# ----------------------------------------------------------------------------------------------------------------
HOSTS = {}


def host(name, svc, off, tz="UTC", az="eu-central-1a"):
    HOSTS[name] = {"name": name, "svc": svc, "off": off, "tz": tz, "az": az,
                   "ip": f"10.40.{len(HOSTS) // 8 + 1}.{10 + len(HOSTS)}"}


for i, off in enumerate([0.004, 12.4, -0.011]):
    host(f"edge-0{i + 1}", "edge", off, az=f"eu-central-1{'abc'[i]}")
for i, off in enumerate([0.012, -0.007, 0.018, -41.2, 0.003, -0.015]):
    host(f"pay-0{i + 1}", "payments-api", off, az=f"eu-central-1{'abc'[i % 3]}")
for i, off in enumerate([0.009, 83.7, -0.004]):
    host(f"idem-0{i + 1}", "idem-store", off, az=f"eu-central-1{'abc'[i]}")
for i, off in enumerate([0.006, -0.013, 0.002, 0.010]):
    host(f"ledger-0{i + 1}", "ledger", off, tz="Europe/Berlin", az=f"eu-central-1{'abc'[i % 3]}")
for i, off in enumerate([0.005, -2.0, 0.001]):
    host(f"risk-0{i + 1}", "risk-scorer", off, az=f"eu-central-1{'abc'[i]}")
for i, off in enumerate([0.002, -0.006]):
    host(f"notif-0{i + 1}", "notifier", off)
for i, off in enumerate([-0.003, 0.008]):
    host(f"fx-0{i + 1}", "fx-quotes", off)
RISK3_OFFLINE = T("2026-11-17 12:10:04")


def local(h, t):
    """What host h's clock shows at true UTC time t (as a naive datetime in the host's own zone)."""
    x = t + timedelta(seconds=HOSTS[h]["off"])
    if HOSTS[h]["tz"] == "Europe/Berlin":
        x += BERLIN
    return x


# ----------------------------------------------------------------------------------------------------------------
# Config repository: commits (true UTC time, author, tz offset hours, message, changes)
# ----------------------------------------------------------------------------------------------------------------
AUTHORS = {"pn": ("Priya Natarajan", "priya.natarajan@quillfeather.example", 5.5),
           "mk": ("Marcus Kell", "marcus.kell@quillfeather.example", -8),
           "ao": ("Aoife O'Brien", "aoife.obrien@quillfeather.example", 0),
           "jd": ("Jonas Dahl", "jonas.dahl@quillfeather.example", 1),
           "rs": ("Rafael Souza", "rafael.souza@quillfeather.example", -3),
           "tw": ("Tamika Wells", "tamika.wells@quillfeather.example", -5)}
TREE = {
    "services/idem-store/pool.yaml": {"redis": {"max_connections": 400, "min_idle": 20, "acquire_timeout_ms": 200},
                                      "ttl_hours": 24},
    "services/idem-store/server.yaml": {"worker_threads": 16, "port": 7400, "log_level": "info"},
    "services/payments-api/client.yaml": {"idem": {"timeout_ms": 250, "fail_open": True},
                                          "ledger": {"timeout_ms": 900}, "risk": {"timeout_ms": 300}},
    "services/payments-api/retry.yaml": {"idem": {"max_attempts": 2, "backoff_ms": 50}, "ledger": {"max_attempts": 2}},
    "services/risk-scorer/thresholds.yaml": {"review": 0.72, "block": 0.93, "model": "v2.13"},
    "services/ledger/db.yaml": {"pool": {"max": 60, "min": 10}, "failover": {"detect_ms": 5000}},
    "services/notifier/templates.yaml": {"refund_failed": "v3", "payment_receipt": "v7", "payout_sent": "v2"},
    "services/fx-quotes/providers.yaml": {"weights": {"ecb": 0.4, "bank_a": 0.35, "bank_b": 0.25}, "cache_s": 30},
    "services/edge/routes.yaml": {"upstream_timeout_ms": 1200, "max_body_kb": 64},
}


def get(tree, path, key):
    d = tree[path]
    for k in key.split("."):
        d = d[k]
    return d


def put(tree, path, key, val):
    d = tree[path]
    ks = key.split(".")
    for k in ks[:-1]:
        d = d[k]
    d[ks[-1]] = val


commits = []


def commit(t, who, msg, changes, body=""):
    commits.append({"t": T(t), "who": who, "msg": msg, "changes": changes, "body": body})


# history over three weeks before the incident
HIST_CHANGES = [("services/notifier/templates.yaml", "payment_receipt"), ("services/fx-quotes/providers.yaml", "cache_s"),
                ("services/ledger/db.yaml", "pool.min"), ("services/edge/routes.yaml", "max_body_kb"),
                ("services/risk-scorer/thresholds.yaml", "block"), ("services/idem-store/server.yaml", "log_level"),
                ("services/payments-api/client.yaml", "risk.timeout_ms"), ("services/notifier/templates.yaml", "payout_sent")]
t = DAY - timedelta(days=21)
k = 0
while t < DAY:
    t += timedelta(hours=R.uniform(6, 30))
    if t.weekday() >= 5 or t >= DAY:
        continue
    k += 1
    path, key = R.choice(HIST_CHANGES)
    cur = get(TREE, path, key)
    if isinstance(cur, bool):
        new = cur
    elif isinstance(cur, int):
        new = cur + R.choice([-5, 5, 10]) if cur > 20 else cur + R.choice([-1, 1])
    elif isinstance(cur, float):
        new = round(cur + R.choice([-0.01, 0.01]), 2)
    else:
        new = f"v{int(cur[1:]) + 1}" if cur.startswith("v") and cur[1:].isdigit() else cur
    commit(t.strftime("%Y-%m-%d %H:%M:%S"), R.choice(list(AUTHORS)), f"{path.split('/')[1]}: adjust {key}",
           [(path, key, new)])
commit("2026-11-17 09:12:44", "tw", "notifier: add template for refund_failed v4",
       [("services/notifier/templates.yaml", "refund_failed", "v4")])
commit("2026-11-17 11:05:10", "jd", "fx-quotes: rebalance provider weights",
       [("services/fx-quotes/providers.yaml", "weights.bank_a", 0.3), ("services/fx-quotes/providers.yaml", "weights.bank_b", 0.3)])
commit("2026-11-17 13:28:03", "mk", "payments-api: raise idem retry budget",
       [("services/payments-api/retry.yaml", "idem.max_attempts", 4)],
       "More attempts against idem-store before giving up; it has had a few slow calls this week.")
commit("2026-11-17 13:41:07", "pn", "idem-store: connection pool tuning",
       [("services/idem-store/pool.yaml", "redis.max_connections", 40), ("services/idem-store/pool.yaml", "redis.min_idle", 10),
        ("services/idem-store/server.yaml", "worker_threads", 24)],
       "Fewer idle connections per node, more workers. Load test LT-311 looked fine.")
commit("2026-11-17 13:47:19", "mk", "risk-scorer: lower review threshold",
       [("services/risk-scorer/thresholds.yaml", "review", 0.70)])
commit("2026-11-17 14:40:55", "ao", None, None)  # revert of the risk commit, filled below
commit("2026-11-17 15:06:31", "tw", "idem-store: max_connections back to 400",
       [("services/idem-store/pool.yaml", "redis.max_connections", 400)], "Incident INC-4471.")
commit("2026-11-17 16:22:09", "jd", "notifier: copy fix in payout_sent", [("services/notifier/templates.yaml", "payout_sent", "v4")])
commits.sort(key=lambda c: c["t"])
# hashes
parent = "0" * 40
for c in commits:
    h = hashlib.sha1(f"{parent}{c['t']}{c['who']}{c['msg']}".encode()).hexdigest()
    c["hash"], c["parent"] = h, parent
    parent = h
BAD = next(c for c in commits if c["msg"] == "idem-store: connection pool tuning")
RISKC = next(c for c in commits if c["msg"] == "risk-scorer: lower review threshold")
RETRY = next(c for c in commits if c["msg"] == "payments-api: raise idem retry budget")
FIX = next(c for c in commits if c["msg"] == "idem-store: max_connections back to 400")
REV = next(c for c in commits if c["msg"] is None)
REV["msg"] = 'Revert "risk-scorer: lower review threshold"'
REV["changes"] = [("services/risk-scorer/thresholds.yaml", "review", 0.72)]
REV["body"] = f"This reverts commit {RISKC['hash']}.\n\nTrying to stop the payment errors (INC-4471)."
# apply commits to the tree, recording old values, and write patches
tree = json.loads(json.dumps(TREE))


def yaml_dump(d, ind=0):
    out = []
    for k2, v in d.items():
        if isinstance(v, dict):
            out.append(" " * ind + f"{k2}:")
            out += yaml_dump(v, ind + 2)
        else:
            vs = "true" if v is True else ("false" if v is False else str(v))
            out.append(" " * ind + f"{k2}: {vs}")
    return out


patches = {}
for c in commits:
    files = {}
    for path, key, new in c["changes"]:
        files.setdefault(path, [])
    before = {p: yaml_dump(tree[p]) for p in files}
    for path, key, new in c["changes"]:
        put(tree, path, key, new)
    after = {p: yaml_dump(tree[p]) for p in files}
    diff = []
    for p in sorted(files):
        a, b = before[p], after[p]
        diff.append(f"diff --git a/{p} b/{p}")
        diff.append(f"--- a/{p}")
        diff.append(f"+++ b/{p}")
        diff.append(f"@@ -1,{len(a)} +1,{len(b)} @@")
        for x, y in zip(a, b):
            if x == y:
                diff.append(" " + x)
            else:
                diff.append("-" + x)
                diff.append("+" + y)
    c["files"] = sorted(files)
    c["stat"] = {p: sum(1 for x, y in zip(before[p], after[p]) if x != y) for p in files}
    name, email, tzh = AUTHORS[c["who"]]
    lt = c["t"] + timedelta(hours=tzh)
    sign = "+" if tzh >= 0 else "-"
    tzs = f"{sign}{int(abs(tzh)):02d}{int(round((abs(tzh) % 1) * 60)):02d}"
    c["date_str"] = f"{lt:%a %b} {lt.day} {lt:%H:%M:%S %Y} {tzs}"
    c["author"] = f"{name} <{email}>"
    patches[c["hash"]] = (f"From {c['hash']} Mon Sep 17 00:00:00 2001\nFrom: {c['author']}\nDate: {c['date_str']}\n"
                          f"Subject: [PATCH] {c['msg']}\n\n{c['body']}\n---\n" + "\n".join(diff) + "\n")

# ----------------------------------------------------------------------------------------------------------------
# Publication and per-host application of each revision (true times)
# ----------------------------------------------------------------------------------------------------------------
today = [c for c in commits if c["t"] >= DAY]
publish = {c["hash"]: c["t"] + timedelta(seconds=R.uniform(80, 100)) for c in today}
WAVE = {"idem-01": 0, "pay-01": 0, "edge-01": 0, "ledger-01": 0, "risk-01": 0, "notif-01": 0, "fx-01": 0,
        "pay-02": 1, "pay-03": 1, "idem-02": 1, "edge-02": 1, "ledger-02": 1, "risk-02": 1, "fx-02": 1,
        "pay-04": 0, "pay-05": 2, "pay-06": 2, "idem-03": 2, "edge-03": 2, "ledger-03": 2, "ledger-04": 2,
        "risk-03": 2, "notif-02": 2}
apply_t = {}  # (host, hash) -> true time of the "applied" line, or None
agent_events = []  # (host, true time, message)
PHASE = {h: R.uniform(0, 60) for h in HOSTS}
for c in today:
    pub = publish[c["hash"]]
    for h in sorted(HOSTS):
        if h == "risk-03" and pub > RISK3_OFFLINE:
            continue
        base = pub + timedelta(seconds=WAVE[h] * 120)
        # next poll after base
        secs = (base - DAY).total_seconds()
        nxt = math.floor((secs - PHASE[h]) / 60 + 1) * 60 + PHASE[h]
        tp = DAY + timedelta(seconds=nxt)
        apply_t[(h, c["hash"])] = tp + timedelta(seconds=R.uniform(0.4, 1.6))
# forced timings that make the story
apply_t[("idem-01", BAD["hash"])] = T("2026-11-17 13:43:25.412")
apply_t[("pay-04", BAD["hash"])] = T("2026-11-17 13:44:02.118")
for h in sorted(HOSTS):
    if h not in ("idem-01", "pay-04") and (h, BAD["hash"]) in apply_t:
        while apply_t[(h, BAD["hash"])] < apply_t[("idem-01", BAD["hash"])] + timedelta(seconds=3):
            apply_t[(h, BAD["hash"])] += timedelta(seconds=60)
first_bad = min(v for (h, hs), v in apply_t.items() if hs == BAD["hash"])
assert first_bad == apply_t[("idem-01", BAD["hash"])], first_bad
IDEM3_FAIL = apply_t[("idem-03", BAD["hash"])]
apply_t[("idem-03", BAD["hash"])] = T("2026-11-17 13:52:10.640")
# the fix: the last host to apply it is ledger-04; edge-02 applies a little earlier (its clock is fast)
fix_last = T("2026-11-17 15:14:47.603")
for h in sorted(HOSTS):
    if (h, FIX["hash"]) in apply_t and apply_t[(h, FIX["hash"])] >= fix_last - timedelta(seconds=10):
        apply_t[(h, FIX["hash"])] = fix_last - timedelta(seconds=R.uniform(12, 90))
for h in ("idem-01", "idem-02", "idem-03"):
    if apply_t[(h, FIX["hash"])] > fix_last - timedelta(seconds=45):
        apply_t[(h, FIX["hash"])] = fix_last - timedelta(seconds=R.uniform(45, 90))
apply_t[("ledger-04", FIX["hash"])] = fix_last
apply_t[("edge-02", FIX["hash"])] = T("2026-11-17 15:14:41.208")
assert max(v for (h, hs), v in apply_t.items() if hs == FIX["hash"]) == fix_last
for h in sorted(HOSTS):
    seq_ = [apply_t[(h, c["hash"])] for c in today if (h, c["hash"]) in apply_t]
    assert seq_ == sorted(seq_), h
for (h, hs), t_ in apply_t.items():
    c = next(x for x in today if x["hash"] == hs)
    agent_events.append((h, t_ - timedelta(seconds=R.uniform(0.6, 1.2)), f"fetching revision {hs[:7]}"))
    if h == "idem-03" and hs == BAD["hash"]:
        agent_events.append((h, IDEM3_FAIL, f"apply of {hs[:7]} failed: write /var/lib/cfgagent/stage: no space left on device; will retry"))
        agent_events.append((h, t_ - timedelta(seconds=25), "disk cleanup freed 2.1 GiB, retrying"))
    svc = HOSTS[h]["svc"]
    touched = any(f"services/{svc}/" in p for p in c["files"])
    msg = f"applied revision {hs[:7]} ({len(c['files'])} files)" + (f"; reloaded {svc}" if touched else "; no change for this host")
    agent_events.append((h, t_, msg))
bad_hosts = sorted(h for (h, hs) in apply_t if hs == BAD["hash"])

# ----------------------------------------------------------------------------------------------------------------
# Incident state
# ----------------------------------------------------------------------------------------------------------------
idem_down = {}  # idem host -> (start, end) true times of pool exhaustion
for h in ("idem-01", "idem-02", "idem-03"):
    s = apply_t[(h, BAD["hash"])] + timedelta(seconds=R.uniform(20, 40))
    e = apply_t[(h, FIX["hash"])] + timedelta(seconds=R.uniform(4, 9))
    idem_down[h] = (s, e)
idem_down["idem-01"] = (T("2026-11-17 13:43:52.317"), idem_down["idem-01"][1])
FIRST_ERR = idem_down["idem-01"][0]
retry_from = {h: apply_t[(h, RETRY["hash"])] for h in HOSTS if HOSTS[h]["svc"] == "payments-api"}
LEDGER_FAILOVER = T("2026-11-17 14:21:37.412")
LEDGER_BAD = (T("2026-11-17 14:14:50"), LEDGER_FAILOVER + timedelta(seconds=19))
RISK_DEPLOY = {"risk-01": T("2026-11-17 14:02:12"), "risk-02": T("2026-11-17 14:03:47")}

# ----------------------------------------------------------------------------------------------------------------
# Merchants, keys, currencies
# ----------------------------------------------------------------------------------------------------------------
CUR = {"EUR": 2, "GBP": 2, "USD": 2, "SEK": 2, "JPY": 0}
RATES = {"EUR": 1.0, "GBP": 0.8712, "USD": 1.0571, "SEK": 11.4810, "JPY": 163.42}
MNAMES = ["Lumen Travel", "Kestrel Books", "Orbit Fitness", "Nadir Electronics", "Pelican Pets", "Saffron Kitchen",
          "Tidewater Tickets", "Vela Fashion", "Granite Hardware", "Harbor Florist", "Indigo Games", "Juniper Wellness",
          "Koi Sushi Delivery", "Lantern Rides", "Meridian Hotels", "Nimbus Cloud Storage", "Opal Jewelry",
          "Pinecone Outdoor", "Quarry Climbing", "Rook Chess Club", "Sable Coffee", "Tango Dance School",
          "Umber Art Supplies", "Vireo Birding", "Wren Stationery", "Yarrow Herbs", "Zephyr Bikes", "Atlas Movers",
          "Beacon Insurance", "Cobalt Gaming", "Delta Language School", "Ember Candles", "Fjord Fishing Gear",
          "Gale Kites", "Hollow Bakery", "Ivy Garden Center"]
merchants = []
for i, nm in enumerate(MNAMES):
    mid = f"M-{1001 + i * 3}"
    cur = R.choice(["EUR", "EUR", "EUR", "GBP", "USD", "SEK", "JPY"])
    w = R.uniform(0.3, 2.0)
    auth = "oauth" if R.random() < 0.3 else "key"
    merchants.append({"id": mid, "name": nm, "cur": cur, "w": w, "auth": auth, "keys": [], "clients": [],
                      "orderkeys": R.random() < 0.25})
TOP_OAUTH = merchants[0]  # Lumen Travel, busy, OAuth only
TOP_OAUTH.update({"w": 6.5, "auth": "oauth", "cur": "EUR"})
TOP_KEY = merchants[1]  # Kestrel Books, busy, API key
TOP_KEY.update({"w": 5.2, "auth": "key", "cur": "GBP"})
JPYM = merchants[2]
JPYM.update({"cur": "JPY", "w": 3.0, "auth": "key"})
for m in merchants[3:8]:
    m["orderkeys"] = True
for m in merchants:
    if m["auth"] == "key":
        n = R.choice([1, 1, 2, 3])
        for j in range(n):
            m["keys"].append(f"mk_live_{''.join(R.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(12))}")
    else:
        m["clients"].append(f"cli_{''.join(R.choice('0123456789abcdef') for _ in range(10))}")
        if R.random() < 0.4:
            m["clients"].append(f"cli_{''.join(R.choice('0123456789abcdef') for _ in range(10))}")
MW = [m["w"] for m in merchants]

# ----------------------------------------------------------------------------------------------------------------
# Request simulation
# ----------------------------------------------------------------------------------------------------------------
lines = {h: [] for h in HOSTS}  # (true time, text) ; text formatted later with host clock
edge_reqs = []  # (true t, edge host, rid, status, merchant id, auth)
charges = []  # dict(id, merchant, key, amount_minor, cur, status, created true)
pay_seq = [0]
rid_seq = [0]


def new_rid():
    rid_seq[0] += 1
    return hashlib.md5(f"rid{rid_seq[0]}".encode()).hexdigest()[:16]


def idem_for(m, key):
    return ["idem-01", "idem-02", "idem-03"][int(hashlib.md5(f"{m['id']}/{key}".encode()).hexdigest(), 16) % 3]


def in_down(h, t):
    s, e = idem_down[h]
    return s <= t <= e


pending = []  # retries: (t, merchant, key, amount, attempt)
order_counter = {}


def make_charge(m, key, amount, t, status="captured"):
    pay_seq[0] += 1
    ch = {"id": f"pay_{pay_seq[0]:07d}", "m": m["id"], "key": key, "amount": amount, "cur": m["cur"], "status": status,
          "t": t}
    charges.append(ch)
    return ch


def do_request(t, m, key, amount, attempt, force_pay=None, force_edge=None):
    edge = force_edge or R.choice(["edge-01", "edge-02", "edge-03"])
    pay = force_pay or R.choice(["pay-01", "pay-02", "pay-03", "pay-04", "pay-05", "pay-06"])
    rid = new_rid()
    auth = f"key:{R.choice(m['keys'])}" if m["auth"] == "key" else f"oauth:{R.choice(m['clients'])}"
    ih = idem_for(m, key)
    tp = t + timedelta(milliseconds=R.uniform(2, 6))
    status, latency = 201, R.uniform(90, 320)
    charged = False
    maxa = 4 if tp >= retry_from[pay] else 2
    if in_down(ih, tp):
        ta = tp
        for a in range(1, maxa + 1):
            ta += timedelta(milliseconds=250 + 50)
            lines[pay].append((ta, ("error", "idem-store call failed", {"rid": rid, "err": f"timeout after 250ms ({ih})",
                                                                         "attempt": a})))
            lines[ih].append((ta - timedelta(milliseconds=R.uniform(1, 40)),
                              ("error", "pool exhausted", {"in_use": 40, "max": 40, "wait_ms": 250})))
        if R.random() < 0.5:
            status, latency = 503, (ta - t).total_seconds() * 1000 + R.uniform(3, 9)
            lines[pay].append((ta + timedelta(milliseconds=2), ("error", "idem circuit open, rejecting", {"rid": rid, "status": 503})))
        else:
            lines[pay].append((ta + timedelta(milliseconds=2), ("warn", "idem unavailable, proceeding without idempotency lock",
                                                                {"rid": rid, "key": key})))
            charged = True
            status, latency = 504, 1200 + R.uniform(1, 6)
    else:
        lines[ih].append((tp + timedelta(milliseconds=3), ("debug", "lock acquired", {"key": key})))
        charged = True
    if charged:
        tl = tp + timedelta(milliseconds=R.uniform(60, 180))
        lh = R.choice(["ledger-01", "ledger-02", "ledger-03", "ledger-04"])
        if LEDGER_BAD[0] <= tl <= LEDGER_BAD[1] and (tl >= LEDGER_FAILOVER - timedelta(seconds=40) or R.random() < 0.35):
            lines[lh].append((tl + timedelta(seconds=30 if tl < LEDGER_FAILOVER else 0.2),
                              ("ERROR", "c.q.ledger.db.Pool", "HikariPool-1 - Connection is not available, request timed out after 30000ms.")))
            ch = make_charge(m, key, amount, tl, "failed")
            if status == 201:
                status, latency = 503, R.uniform(900, 1150)
                lines[pay].append((tl, ("error", "ledger post failed", {"rid": rid, "status": 503})))
        else:
            ch = make_charge(m, key, amount, tl)
            lines[lh].append((tl, ("INFO", "c.q.ledger.Posting", f"posted {ch['id']} {m['id']} {amount} {m['cur']}")))
            if status == 201:
                lines[pay].append((tl + timedelta(milliseconds=5), ("info", "payment created", {"rid": rid, "payment": ch["id"]})))
    rk = R.choice(["risk-01", "risk-02"] + (["risk-03"] if t < RISK3_OFFLINE else []))
    if R.random() < 0.15:
        lines[rk].append((tp + timedelta(milliseconds=20), ("scored", rid)))
    te = t + timedelta(milliseconds=latency)
    edge_reqs.append({"t": t, "end": te, "edge": edge, "rid": rid, "status": status, "m": m["id"], "auth": auth,
                      "key": key, "pay": pay, "lat": latency})
    if status >= 500 and attempt < 4:
        pending.append((te + timedelta(seconds=R.uniform(2, 8)), m, key, amount, attempt + 1))
    return status


t = W0
n_order = 0
while t < W1:
    t += timedelta(seconds=R.expovariate(0.42))
    while pending and min(pending, key=lambda x: x[0])[0] <= t:
        p = min(pending, key=lambda x: x[0])
        pending.remove(p)
        do_request(*p)
    m = R.choices(merchants, MW)[0]
    if R.random() < 0.28:  # reads, no idempotency key
        edge = R.choice(["edge-01", "edge-02", "edge-03"])
        st = 200 if R.random() > 0.0025 else 502
        edge_reqs.append({"t": t, "end": t + timedelta(milliseconds=R.uniform(20, 90)), "edge": edge, "rid": new_rid(),
                          "status": st, "m": m["id"], "auth": f"key:{R.choice(m['keys'])}" if m["auth"] == "key" else
                          f"oauth:{R.choice(m['clients'])}", "key": "-", "pay": R.choice(["pay-01", "pay-02", "pay-03",
                                                                                          "pay-04", "pay-05", "pay-06"]),
                          "lat": R.uniform(20, 90), "get": True, "bg": st >= 500})
        continue
    if m["orderkeys"]:
        order_counter[m["id"]] = order_counter.get(m["id"], 1000) + 1
        key = f"order-{order_counter[m['id']]}"
    else:
        key = f"ik_{hashlib.md5(f'{m[chr(105) + chr(100)]}{t}'.encode()).hexdigest()[:20]}"
    exp = CUR[m["cur"]]
    amount = int(round(R.uniform(5, 400) * (RATES[m["cur"]] if m["cur"] != "EUR" else 1) * 10 ** exp))
    if R.random() < 0.0025 and not any(abs((t - x).total_seconds()) < 120 for x in (first_bad, fix_last)):
        edge = R.choice(["edge-01", "edge-02", "edge-03"])
        edge_reqs.append({"t": t, "end": t + timedelta(milliseconds=30), "edge": edge, "rid": new_rid(), "status": 502,
                          "m": m["id"], "auth": f"key:{R.choice(m['keys'])}" if m["auth"] == "key" else
                          f"oauth:{R.choice(m['clients'])}", "key": key, "pay": "-", "lat": 30, "bg": True})
        continue
    if R.random() < 0.02:
        make_charge(m, key, amount, t + timedelta(milliseconds=80), "failed")
        edge_reqs.append({"t": t, "end": t + timedelta(milliseconds=140), "edge": R.choice(["edge-01", "edge-02", "edge-03"]),
                          "rid": new_rid(), "status": 402, "m": m["id"], "auth": f"key:{R.choice(m['keys'])}" if m["auth"] == "key"
                          else f"oauth:{R.choice(m['clients'])}", "key": key, "pay": R.choice(["pay-01", "pay-02"]), "lat": 140})
        continue
    do_request(t, m, key, amount, 1)
# the request that makes pay-04 look first when clocks are not corrected
probe_key = next(k_ for k_ in (f"ik_{hashlib.md5(f'probe{i}'.encode()).hexdigest()[:20]}" for i in range(100))
                 if idem_for(TOP_KEY, k_) == "idem-01")
do_request(T("2026-11-17 13:44:10.330"), TOP_KEY, probe_key, 4210, 4, force_pay="pay-04")
early_m = merchants[5]
early_key = next(k_ for k_ in (f"ik_{hashlib.md5(f'early{i}'.encode()).hexdigest()[:20]}" for i in range(100))
                 if idem_for(early_m, k_) == "idem-01")
do_request(T("2026-11-17 13:43:53.904"), early_m, early_key, 2650, 4, force_pay="pay-02")
for p in sorted(pending, key=lambda x: x[0]):
    do_request(*p)
# no 5xx may sit close to the window edges (so the window is unambiguous)
edge_reqs = [e for e in edge_reqs if not (e.get("bg") and any(abs((e["end"] - x).total_seconds()) < 90 for x in (first_bad, fix_last)))]
assert not any(e["status"] >= 500 and any(abs((e[k_] - x).total_seconds()) < 20 for x in (first_bad, fix_last) for k_ in ("t", "end"))
               for e in edge_reqs)

# idem-store first error lines: exactly at the start of each node's exhaustion
for h, (s, e) in idem_down.items():
    lines[h].append((s, ("error", "pool exhausted", {"in_use": 40, "max": 40, "wait_ms": 250})))
    lines[h].append((e, ("info", "pool recovered", {"in_use": R.randint(80, 140), "max": 400})))
first_err_lines = []
for h in HOSTS:
    for tt, rec in lines[h]:
        if rec[0] in ("error", "warn") and rec[1] in ("pool exhausted", "idem-store call failed"):
            first_err_lines.append((tt, h))
assert min(first_err_lines)[1] == "idem-01" and min(first_err_lines)[0] == FIRST_ERR, min(first_err_lines)
naive_first = min((local(h, tt), h) for tt, h in first_err_lines)
pay_err = [(tt, h) for h in HOSTS if HOSTS[h]["svc"] == "payments-api" for tt, rec in lines[h] if rec[1] == "idem-store call failed"]
first_pay_err = min(pay_err)
naive_first_pay = min((local(h, tt), h) for tt, h in pay_err)
assert first_pay_err[1] != naive_first_pay[1] == "pay-04", (first_pay_err, naive_first_pay)

# auto-void job at 16:00 voids part of the duplicates
by_key = {}
for ch in charges:
    by_key.setdefault((ch["m"], ch["key"]), []).append(ch)
voided = []
for (mid, key), lst in sorted(by_key.items()):
    caps = sorted([c for c in lst if c["status"] == "captured"], key=lambda c: c["t"])
    for c in caps[1:]:
        if R.random() < 0.4:
            c["status"] = "voided"
            voided.append(c)

# background noise lines
for h, hd in HOSTS.items():
    svc = hd["svc"]
    tt = W0
    while tt < W1:
        tt += timedelta(seconds=R.uniform(20, 70) if svc in ("notifier", "fx-quotes", "idem-store") else R.uniform(60, 240))
        if h == "risk-03" and tt > RISK3_OFFLINE:
            break
        if svc == "notifier":
            lines[h].append((tt, ("info", "sent", {"template": R.choice(["payment_receipt", "payout_sent"]), "ms": R.randint(40, 900)})
                             if R.random() > 0.03 else ("error", "smtp relay timeout", {"relay": "mx2"})))
        elif svc == "fx-quotes":
            lines[h].append((tt, ("info", "quote", {"pair": R.choice(["EURGBP", "EURUSD", "EURSEK", "EURJPY"]), "ms": R.randint(3, 40)})
                             if R.random() > 0.04 else ("error", "provider timeout", {"provider": R.choice(["bank_a", "bank_b"])})))
        elif svc == "idem-store":
            lines[h].append((tt, ("info", "stats", {"in_use": R.randint(60, 150) if not in_down(h, tt) else 40,
                                                     "max": 40 if (apply_t.get((h, BAD["hash"]), W1) <= tt < apply_t.get((h, FIX["hash"]), W1)) else 400})))
        elif svc == "ledger":
            lines[h].append((tt, ("INFO", "c.q.ledger.Health", "pool active=%d idle=%d" % (R.randint(5, 40), R.randint(5, 20)))))
        elif svc == "payments-api":
            lines[h].append((tt, ("info", "healthcheck ok", {})))
        elif svc == "risk-scorer":
            lines[h].append((tt, ("model", "v2.14.0" if h in RISK_DEPLOY and tt >= RISK_DEPLOY[h] else "v2.13.4")))
for lh in ("ledger-01", "ledger-02", "ledger-03", "ledger-04"):
    lines[lh].append((LEDGER_FAILOVER + timedelta(milliseconds=R.uniform(0, 300)),
                      ("INFO", "c.q.ledger.db.FailoverListener", "Primary changed: ledger-db-a -> ledger-db-b (failover completed)")))
    lines[lh].append((LEDGER_FAILOVER - timedelta(seconds=6, milliseconds=R.uniform(0, 400)),
                      ("WARN", "c.q.ledger.db.FailoverListener", "Primary ledger-db-a not responding, waiting for failover")))

# ----------------------------------------------------------------------------------------------------------------
# Write
# ----------------------------------------------------------------------------------------------------------------
if os.path.isdir(OUT):
    shutil.rmtree(OUT)


def epoch(t):
    return (t - EPOCH).total_seconds()


def fmt_line(h, tt, rec):
    svc = HOSTS[h]["svc"]
    lt = local(h, tt)
    if svc == "payments-api" or svc == "notifier":
        lvl, msg, kv = rec
        d = {"ts": lt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{lt.microsecond // 1000:03d}+00:00", "level": lvl, "host": h,
             "svc": svc, "msg": msg}
        d.update(kv)
        return json.dumps(d)
    if svc in ("idem-store", "fx-quotes"):
        lvl, msg, kv = rec
        extra = " ".join(f"{k2}={v}" for k2, v in kv.items())
        return f"t={epoch(lt):.3f} lvl={lvl} host={h} msg=\"{msg}\" {extra}".rstrip()
    if svc == "ledger":
        lvl, logger, msg = rec
        return f"{lt:%Y-%m-%d %H:%M:%S},{lt.microsecond // 1000:03d} {lvl:<5} [ledger-worker-{R.randint(1, 16)}] {logger} - {msg}"
    if svc == "risk-scorer":
        if rec[0] == "scored":
            return f"{lt:%b} {lt.day:2d} {lt:%H:%M:%S} {h} risk-scorer[2231]: scored rid={rec[1]} score={R.random():.3f}"
        return f"{lt:%b} {lt.day:2d} {lt:%H:%M:%S} {h} risk-scorer[2231]: heartbeat model={rec[1]}"
    raise ValueError(svc)


def slot(lt):
    return lt.replace(minute=lt.minute // 15 * 15, second=0, microsecond=0)


for h, lst in lines.items():
    svc = HOSTS[h]["svc"]
    if svc == "edge":
        continue
    by = {}
    for tt, rec in sorted(lst, key=lambda x: x[0]):
        lt = local(h, tt)
        by.setdefault(slot(lt), []).append(fmt_line(h, tt, rec))
    for s in sorted(by):
        write(f"logs/{h}/{svc}-{s:%Y%m%dT%H%M}.log", "\n".join(by[s]) + "\n")

# edge access logs (+ the re-shipped copy of edge-03 for 13:00-15:59)
by = {}
for e in sorted(edge_reqs, key=lambda x: x["end"]):
    h = e["edge"]
    lt = local(h, e["end"])
    method, path = ("GET", f"/v1/payments/pay_{R.randint(1, 9999999):07d}") if e.get("get") else ("POST", "/v1/payments")
    up = e["pay"] if e["pay"] != "-" else "-"
    line = (f"{lt:%Y-%m-%dT%H:%M:%S}.{lt.microsecond // 1000:03d}Z {h} rid={e['rid']} method={method} path={path} "
            f"status={e['status']} upstream={up} latency_ms={int(e['lat'])} auth={e['auth']} "
            f"idem={e['key'] if not e.get('get') else '-'} bytes={R.randint(120, 900)}")
    by.setdefault((h, slot(lt)), []).append(line)
for (h, s), lst in sorted(by.items()):
    write(f"logs/{h}/access-{s:%Y%m%dT%H%M}.log", "\n".join(lst) + "\n")
    if h == "edge-03" and 13 <= s.hour <= 15:
        write(f"logs/edge-03-reshipped/access-{s:%Y%m%dT%H%M}.log", "\n".join(lst) + "\n")
write("logs/edge-03-reshipped/README", "Re-sent by the log shipper after its buffer was restored on 2026-11-18.\n")

# config agent and chrony per host
for h in sorted(HOSTS):
    ev = sorted([e for e in agent_events if e[0] == h], key=lambda x: x[1])
    tt = W0 + timedelta(seconds=PHASE[h])
    beats = []
    while tt < W1:
        if not (h == "risk-03" and tt > RISK3_OFFLINE):
            beats.append((tt, "poll: up to date"))
        tt += timedelta(minutes=5)
    allev = sorted([(t_, m_) for _, t_, m_ in ev] + beats, key=lambda x: x[0])
    out = [f"{local(h, t_):%Y-%m-%d %H:%M:%S}.{local(h, t_).microsecond // 1000:03d} cfgagent[811]: {m_}" for t_, m_ in allev]
    if h == "risk-03":
        out.append(f"{local(h, RISK3_OFFLINE):%Y-%m-%d %H:%M:%S}.000 cfgagent[811]: received SIGTERM, shutting down (host maintenance)")
    write(f"logs/{h}/cfgagent.log", "\n".join(out) + "\n")
    out = []
    tt = W0
    while tt < W1:
        if h == "risk-03" and tt > RISK3_OFFLINE:
            break
        off = HOSTS[h]["off"] + R.uniform(-0.002, 0.002)
        word = "fast" if off >= 0 else "slow"
        out.append(f"{local(h, tt):%Y-%m-%d %H:%M:%S} Reference ID A9FEA97B (169.254.169.123) Stratum 3 "
                   f"System time {abs(off):.6f} seconds {word} of NTP time Last offset {R.uniform(-0.0001, 0.0001):+.6f} seconds")
        tt += timedelta(minutes=15)
    write(f"logs/{h}/chrony-tracking.log", "\n".join(out) + "\n")

# inventory
inv = ["hosts:"]
for h in sorted(HOSTS):
    hd = HOSTS[h]
    inv += [f"  - name: {h}", f"    service: {hd['svc']}", f"    az: {hd['az']}", f"    ip: {hd['ip']}", f"    timezone: {hd['tz']}"]
    if h == "risk-03":
        inv.append("    note: in maintenance from 2026-11-17 12:10 UTC")
write("inventory/hosts.yaml", "\n".join(inv) + "\n")

# config repo
log = []
for c in reversed(commits):
    log.append(f"commit {c['hash']}")
    log.append(f"Author: {c['author']}")
    log.append(f"Date:   {c['date_str']}")
    log.append("")
    log.append(f"    {c['msg']}")
    if c["body"]:
        log.append("")
        for bl in c["body"].split("\n"):
            log.append(f"    {bl}".rstrip())
    log.append("")
    for p in c["files"]:
        n = c["stat"][p]
        log.append(f" {p} | {2 * n} {'+' * n}{'-' * n}")
    log.append(f" {len(c['files'])} file{'s' if len(c['files']) > 1 else ''} changed")
    log.append("")
write("config-repo/git-log.txt", "\n".join(log) + "\n")
for h_, ptxt in patches.items():
    write(f"config-repo/patches/{h_}.patch", ptxt)
for p in sorted(tree):
    write(f"config-repo/tree/{p}", "\n".join(yaml_dump(tree[p])) + "\n")
pub_lines = [f"{publish[c['hash']]:%Y-%m-%dT%H:%M:%SZ} published {c['hash'][:7]} to channel prod" for c in today]
write("config-repo/publish.log", "\n".join(pub_lines) + "\n")

# deploys, pager, chat
dep = []
for h, t_ in sorted(RISK_DEPLOY.items()):
    dep.append({"time": t_.strftime("%Y-%m-%dT%H:%M:%SZ"), "service": "risk-scorer", "host": h, "version": "v2.14.0",
                "result": "success", "by": "deploy-bot"})
dep.append({"time": "2026-11-17T14:05:40Z", "service": "risk-scorer", "host": "risk-03", "version": "v2.14.0",
            "result": "failed: host unreachable", "by": "deploy-bot"})
dep.append({"time": "2026-11-17T10:31:02Z", "service": "notifier", "host": "notif-01", "version": "v5.2.1", "result": "success", "by": "deploy-bot"})
dep.append({"time": "2026-11-17T10:33:15Z", "service": "notifier", "host": "notif-02", "version": "v5.2.1", "result": "success", "by": "deploy-bot"})
dep.sort(key=lambda x: x["time"])
write("deploys/deploy-2026-11-17.jsonl", "".join(json.dumps(d) + "\n" for d in dep))
alerts = [("2026-11-17T13:45:41Z", "edge: 5xx ratio above 2% for 1m", "firing"),
          ("2026-11-17T13:46:12Z", "payments-api: idem-store error rate high", "firing"),
          ("2026-11-17T14:18:30Z", "ledger: db pool saturation", "firing"),
          ("2026-11-17T14:23:02Z", "ledger: db pool saturation", "resolved"),
          ("2026-11-17T15:16:40Z", "edge: 5xx ratio above 2% for 1m", "resolved"),
          ("2026-11-17T15:17:05Z", "payments-api: idem-store error rate high", "resolved"),
          ("2026-11-17T11:20:13Z", "notifier: smtp relay latency", "firing"),
          ("2026-11-17T11:41:50Z", "notifier: smtp relay latency", "resolved")]
write("pager/alerts.jsonl", "".join(json.dumps({"at": a, "alert": b, "state": c}) + "\n" for a, b, c in sorted(alerts)))
chat = [("13:47:02", "tamika", "paged: edge 5xx and idem-store errors. looking"),
        ("13:49:40", "rafael", "risk-scorer got a threshold change a few minutes ago, could that be it?"),
        ("13:55:12", "tamika", "payments-api is timing out on idem-store calls on most nodes"),
        ("14:03:30", "rafael", "risk-scorer 2.14.0 deploy just went out too, rolling it back would be easy"),
        ("14:22:15", "jonas", "ledger DB just failed over! that is what broke everything?"),
        ("14:24:40", "tamika", "ledger is back, errors continue, it's not the DB"),
        ("14:39:02", "aoife", "reverting the risk threshold commit to rule it out"),
        ("14:52:33", "tamika", "no change after the revert. idem-store nodes say pool exhausted at 40/40, why only 40?"),
        ("15:05:20", "tamika", "found it, pushing max_connections back to 400"),
        ("15:18:10", "tamika", "errors gone on all nodes. customers report double charges, need numbers"),
        ("15:20:44", "jonas", "from the ledger logs it looked like the failover happened at 15:21, which is after the start anyway")]
write("chat/inc-4471-channel.json", json.dumps({"channel": "#inc-4471", "exported_by": "tamika",
      "messages": [{"ts": f"{epoch(T('2026-11-17 ' + a)):.6f}", "user": b, "text": c} for a, b, c in chat]}, indent=1))

# payments export and auto-void log, merchants, keys, fx
rows = ["payment_id,merchant_id,idempotency_key,amount_minor,currency,status,created_at"]
for ch in sorted(charges, key=lambda c: c["t"]):
    rows.append(f"{ch['id']},{ch['m']},{ch['key']},{ch['amount']},{ch['cur']},{ch['status']},{ch['t']:%Y-%m-%dT%H:%M:%S.%f}Z")
write("db/payments_2026-11-17_export.csv", "\n".join(rows) + "\n")
write("db/README.txt", "Export of the payments table for charges created 2026-11-17 10:00-19:00 UTC, taken 2026-11-17 23:59 UTC.\n"
      "Statuses: captured, voided (reversed before settlement), failed.\n")
av = [f"{T('2026-11-17 16:00:00') + timedelta(seconds=i * 0.7):%Y-%m-%dT%H:%M:%S}Z autovoid: voided {c['id']} "
      f"(duplicate of idempotency key {c['key']} for {c['m']})" for i, c in enumerate(sorted(voided, key=lambda c: c["id"]))]
write("db/autovoid-2026-11-17.log", "\n".join(av) + "\n")
write("merchants/merchants.csv", "merchant_id,name,settlement_currency\n" +
      "".join(f"{m['id']},{m['name']},{m['cur']}\n" for m in merchants))
krows = ["key_id,merchant_id,created,revoked"]
for m in merchants:
    for j, k_ in enumerate(m["keys"]):
        krows.append(f"{k_},{m['id']},2026-0{R.randint(1, 9)}-1{R.randint(0, 9)},{'' if j == len(m['keys']) - 1 else '2026-11-' + str(R.randint(18, 28))}")
write("merchants/api_keys.csv", "\n".join(krows) + "\n")
write("merchants/oauth_clients.json", json.dumps({"clients": [{"client_id": c_, "merchant": m["id"], "scopes": ["payments:write"]}
                                                              for m in merchants for c_ in m["clients"]]}, indent=1))
write("fx/rates_2026-11-17.json", json.dumps({"base": "EUR", "date": "2026-11-17", "rates": {k_: v for k_, v in RATES.items() if k_ != "EUR"}}, indent=1))
write("fx/iso4217_minor_units.csv", "currency,minor_unit_digits\nEUR,2\nGBP,2\nUSD,2\nSEK,2\nJPY,0\nCHF,2\n")
write("README.txt", """Quillfeather Payments - incident INC-4471 (17 November 2026) - collected data
==========================================================================

  logs/<host>/      application logs (15-minute files, named by the host's own clock), config agent log, chrony tracking
  logs/edge-03-reshipped/   see README inside
  inventory/        hosts, services, time zones
  config-repo/      configuration repository: git log, one patch per commit, current tree, publish log
  deploys/          deploy tool log
  pager/            alerts
  chat/             incident channel export (ts = unix time)
  db/               payments export, auto-void job log
  merchants/        merchants, API keys, OAuth clients
  fx/               rates used for reporting
""")

# ----------------------------------------------------------------------------------------------------------------
# Truth
# ----------------------------------------------------------------------------------------------------------------
win = [e for e in edge_reqs if e["status"] >= 500 and first_bad <= e["end"] <= fix_last]
cnt = {}
for e in win:
    cnt[e["m"]] = cnt.get(e["m"], 0) + 1
key_only = {}
for e in win:
    if e["auth"].startswith("key:"):
        key_only[e["m"]] = key_only.get(e["m"], 0) + 1
dups = []
for (mid, key), lst in by_key.items():
    caps = sorted([c for c in lst if c["status"] == "captured"], key=lambda c: c["t"])
    dups += caps[1:]
eur = sum(c["amount"] / 10 ** CUR[c["cur"]] / RATES[c["cur"]] for c in dups)
bad_key = "redis.max_connections"
ANSWER = {
    "q1": BAD["hash"][:7],
    "q2": "services/idem-store/pool.yaml:" + bad_key,
    "q3": min(((v, h) for (h, hs), v in apply_t.items() if hs == BAD["hash"]))[1],
    "q4": FIRST_ERR.strftime("%Y-%m-%d %H:%M:%S"),
    "q5": first_pay_err[1],
    "q6": len(bad_hosts),
    "q7": fix_last.strftime("%Y-%m-%d %H:%M:%S"),
    "q8": len(win),
    "q9": max(cnt, key=cnt.get),
    "q10": len(dups),
    "q11": round(eur, 2),
    "q12": LEDGER_FAILOVER.strftime("%Y-%m-%d %H:%M:%S"),
}
naive_apply = min((local(h, v), h) for (h, hs), v in apply_t.items() if hs == BAD["hash"])
naive_fix = max((local(h, v), h) for (h, hs), v in apply_t.items() if hs == FIX["hash"])
naive_fix_utc_hosts = max((local(h, v), h) for (h, hs), v in apply_t.items() if hs == FIX["hash"] and HOSTS[h]["tz"] == "UTC")
all_caps = {}
for (mid, key), lst in by_key.items():
    all_caps.setdefault(key, []).extend(c for c in lst if c["status"] == "captured")
TRAPS = {
    "trap_q1_risk_commit": RISKC["hash"][:7], "trap_q1_retry_commit": RETRY["hash"][:7],
    "trap_q3_uncorrected_first_apply": [str(naive_apply[0]), naive_apply[1]],
    "trap_q4_uncorrected_first_error": [str(naive_first[0]), naive_first[1]],
    "trap_q5_uncorrected_first_pay_error": [str(naive_first_pay[0]), naive_first_pay[1]],
    "trap_q6_count_applied_lines_or_all_hosts": [len(HOSTS)],
    "trap_q7_ledger_local": [str(naive_fix[0]), naive_fix[1]], "trap_q7_utc_hosts_uncorrected": [str(naive_fix_utc_hosts[0]), naive_fix_utc_hosts[1]],
    "trap_q8_with_reshipped_dup": len(win) + sum(1 for e in win if e["edge"] == "edge-03" and 13 <= local("edge-03", e["end"]).hour <= 15),
    "trap_q9_key_only": max(key_only, key=key_only.get),
    "trap_q10_key_without_merchant": sum(len(v) - 1 for v in all_caps.values() if len(v) > 1),
    "trap_q10_incl_voided": sum(len([c for c in lst if c["status"] != "failed"]) - 1 for lst in by_key.values()
                                if len([c for c in lst if c["status"] != "failed"]) > 1),
    "trap_q11_jpy_as_cents": round(sum(c["amount"] / 100 / RATES[c["cur"]] for c in dups), 2),
    "trap_q12_ledger_local": (LEDGER_FAILOVER + BERLIN).strftime("%Y-%m-%d %H:%M:%S"),
    "counts": {"edge_reqs": len(edge_reqs), "charges": len(charges), "dups": len(dups), "voided": len(voided),
               "top": sorted(cnt.items(), key=lambda x: -x[1])[:3]},
}
print(json.dumps(TRAPS, default=str))
print(json.dumps(ANSWER))
