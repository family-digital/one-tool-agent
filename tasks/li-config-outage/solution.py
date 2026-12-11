#!/usr/bin/env python3
"""Reference solution for li-config-outage: reads data/ and prints the answer object as one JSON line."""
import csv
import glob
import json
import os
import re
from datetime import datetime, timedelta

import yaml

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def P(*a):
    return os.path.join(D, *a)


inv = yaml.safe_load(open(P("inventory", "hosts.yaml")))["hosts"]
HOST = {h["name"]: h for h in inv}

# clock offsets from chrony (host clock minus true time)
OFF = {}
for h in HOST:
    vals = []
    for line in open(P("logs", h, "chrony-tracking.log")):
        m = re.search(r"System time ([\d.]+) seconds (fast|slow)", line)
        vals.append(float(m.group(1)) * (1 if m.group(2) == "fast" else -1))
    vals.sort()
    OFF[h] = vals[len(vals) // 2]


def utc(h, local):
    t = local - timedelta(seconds=OFF[h])
    if HOST[h]["timezone"] == "Europe/Berlin":
        t -= timedelta(hours=1)  # CET in November
    return t


def fmt(t):
    return t.strftime("%Y-%m-%d %H:%M:%S")


def parse_ts(h, line):
    svc = HOST[h]["service"]
    if svc in ("payments-api", "notifier"):
        d = json.loads(line)
        return datetime.strptime(d["ts"][:23], "%Y-%m-%dT%H:%M:%S.%f"), d
    if svc in ("idem-store", "fx-quotes"):
        return datetime(1970, 1, 1) + timedelta(seconds=float(re.match(r"t=([\d.]+)", line).group(1))), line
    if svc == "ledger":
        return datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f"), line
    raise ValueError(svc)


def app_lines(h):
    svc = HOST[h]["service"]
    for fn in sorted(glob.glob(P("logs", h, f"{svc}-*.log"))):
        for line in open(fn, encoding="utf-8"):
            if line.strip():
                yield parse_ts(h, line.rstrip("\n"))


# ---------------------------------------------------------------- the cause: the pool limit in the idem-store errors
limits = set()
for h in HOST:
    if HOST[h]["service"] == "idem-store":
        for t, line in app_lines(h):
            if 'msg="pool exhausted"' in line:
                limits.add(int(re.search(r"max=(\d+)", line).group(1)))
assert len(limits) == 1
limit = limits.pop()

# config repo: commits, patches
commits = []
for block in open(P("config-repo", "git-log.txt")).read().split("\ncommit ")[0:]:
    block = block[7:] if block.startswith("commit ") else block
    full = block.split("\n", 1)[0].strip()
    m = re.search(r"Date:\s+\w+ (\w+ \d+ [\d:]+ \d+) ([+-]\d{4})", block)
    lt = datetime.strptime(m.group(1), "%b %d %H:%M:%S %Y")
    sign = 1 if m.group(2)[0] == "+" else -1
    t = lt - sign * timedelta(hours=int(m.group(2)[1:3]), minutes=int(m.group(2)[3:]))
    commits.append({"hash": full, "t": t})


def patch_changes(full):
    txt = open(P("config-repo", "patches", f"{full}.patch")).read()
    out = []
    path = None
    stack = []
    prev_minus = None
    for line in txt.split("\n"):
        if line.startswith("+++ b/"):
            path, stack = line[6:], []
            continue
        if path is None or line.startswith(("---", "@@", "diff")) or not line:
            continue
        body = line[1:]
        ind = len(body) - len(body.lstrip())
        key, _, val = body.strip().partition(":")
        stack = [s for s in stack if s[0] < ind]
        if not val.strip():
            stack.append((ind, key))
            continue
        dotted = ".".join([s[1] for s in stack] + [key])
        if line[0] == "-":
            prev_minus = (dotted, val.strip())
        elif line[0] == "+":
            out.append((path, dotted, prev_minus[1] if prev_minus and prev_minus[0] == dotted else None, val.strip()))
    return out


bad = None
for c in commits:
    c["changes"] = patch_changes(c["hash"])
    for path, key, old, new in c["changes"]:
        if path.startswith("services/idem-store/") and new == str(limit) and old and int(old) > limit:
            bad, bad_path, bad_key, bad_old = c, path, key, old
q1 = bad["hash"][:7]
q2 = f"{bad_path}:{bad_key}"
fix = min((c for c in commits if c["t"] > bad["t"] and any(p == bad_path and k == bad_key and n == bad_old
                                                             for p, k, o, n in c["changes"])), key=lambda c: c["t"])

# config agent
applied = {}
for h in HOST:
    for line in open(P("logs", h, "cfgagent.log")):
        m = re.match(r"([\d-]+ [\d:.]+) cfgagent\[\d+\]: applied revision (\w+)", line)
        if m:
            applied.setdefault(m.group(2), {})[h] = utc(h, datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f"))
bad_apply = applied[q1]
first_apply = min(bad_apply.values())
q3 = min(bad_apply, key=bad_apply.get)
q6 = len(bad_apply)
fix_done = max(applied[fix["hash"][:7]].values())
q7 = fmt(fix_done)

# first errors
errs = []
for h in HOST:
    svc = HOST[h]["service"]
    if svc not in ("idem-store", "payments-api"):
        continue
    for t, rec in app_lines(h):
        if svc == "idem-store" and 'msg="pool exhausted"' in rec:
            errs.append((utc(h, t), h))
        if svc == "payments-api" and rec["msg"] == "idem-store call failed":
            errs.append((utc(h, t), h))
q4 = fmt(min(errs)[0])
q5 = min(e for e in errs if HOST[e[1]]["service"] == "payments-api")[1]

# edge 5xx in the window, mapped to merchants
key_m = {r["key_id"]: r["merchant_id"] for r in csv.DictReader(open(P("merchants", "api_keys.csv")))}
cli_m = {c["client_id"]: c["merchant"] for c in json.load(open(P("merchants", "oauth_clients.json")))["clients"]}
seen = set()
cnt = {}
n5 = 0
for h in sorted(HOST):
    if HOST[h]["service"] != "edge":
        continue
    for fn in sorted(glob.glob(P("logs", h, "access-*.log"))):
        for line in open(fn):
            kv = dict(re.findall(r"(\w+)=(\S+)", line))
            t = utc(h, datetime.strptime(line[:23], "%Y-%m-%dT%H:%M:%S.%f"))
            if int(kv["status"]) >= 500 and first_apply <= t <= fix_done and kv["rid"] not in seen:
                seen.add(kv["rid"])
                n5 += 1
                kind, ident = kv["auth"].split(":", 1)
                m = key_m[ident] if kind == "key" else cli_m[ident]
                cnt[m] = cnt.get(m, 0) + 1
q8 = n5
q9 = max(cnt, key=cnt.get)

# duplicate charges still captured
digits = {r["currency"]: int(r["minor_unit_digits"]) for r in csv.DictReader(open(P("fx", "iso4217_minor_units.csv")))}
rates = json.load(open(P("fx", "rates_2026-11-17.json")))["rates"]
rates["EUR"] = 1.0
groups = {}
for r in csv.DictReader(open(P("db", "payments_2026-11-17_export.csv"))):
    if r["status"] == "captured":
        groups.setdefault((r["merchant_id"], r["idempotency_key"]), []).append(r)
dups = [r for g in groups.values() for r in sorted(g, key=lambda r: r["created_at"])[1:]]
q10 = len(dups)
q11 = round(sum(int(r["amount_minor"]) / 10 ** digits[r["currency"]] / rates[r["currency"]] for r in dups), 2)

# ledger failover
fo = []
for h in HOST:
    if HOST[h]["service"] == "ledger":
        for t, line in app_lines(h):
            if "failover completed" in line:
                fo.append(utc(h, t))
q12 = fmt(min(fo))

print(json.dumps({"q1": q1, "q2": q2, "q3": q3, "q4": q4, "q5": q5, "q6": q6, "q7": q7, "q8": q8, "q9": q9,
                  "q10": q10, "q11": q11, "q12": q12}))
