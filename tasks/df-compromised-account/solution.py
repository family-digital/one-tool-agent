"""Reference solution for df-compromised-account: reads data/ only."""
import glob
import ipaddress
import json
import re
from collections import Counter, defaultdict

import pandas as pd

emp = pd.read_csv("data/directory/employees.csv")
who = {}
for u, e in zip(emp["username"], emp["email"]):
    who[u.lower()] = u
    who[e.lower()] = u

vpn = [ipaddress.ip_network(l.strip()) for l in open("data/network/vpn_egress.txt")
       if l.strip() and not l.startswith("#")]


def in_vpn(ip):
    a = ipaddress.ip_address(ip)
    return any(a in n for n in vpn)


auth = []
for path in sorted(glob.glob("data/auth/*.jsonl")):
    auth += [json.loads(l) for l in open(path)]
auth.sort(key=lambda r: r["ts"])

# 1. credential stuffing sources: addresses that tried logins which do not exist
unknown = Counter(r["ip"] for r in auth if r["event"] == "password_check" and r["result"] == "unknown_user")
bots = {ip for ip, n in unknown.items() if n >= 5}
hits = {}
for r in auth:
    if r["event"] == "password_check" and r["result"] == "ok" and r["ip"] in bots:
        u = who.get(r["login"].lower())
        if u:
            hits.setdefault(u, r["ts"])
print("# stuffing hits:", hits)

# 2. sessions of those accounts after the hit, from outside the VPN, on a device the employee never used before it
known = defaultdict(set)
cand = defaultdict(set)
for r in auth:
    if r["event"] != "session_issued":
        continue
    u = r["user"]
    if u in hits and r["ts"] > hits[u]:
        if r["ip"] not in bots and not in_vpn(r["ip"]) and r["device"] and r["device"] not in known[u]:
            cand[u].add(r["session"])
            continue
    if u not in hits or r["ts"] < hits[u]:
        if r["device"]:
            known[u].add(r["device"])
dev_of = {r["session"]: r["device"] for r in auth if r["event"] == "session_issued"}

# 3. exports made in those sessions
pat = re.compile(r'^(\S+) - (\S+) \[([^\]]+)\] "GET (\S+) HTTP/1.1" (\d+) (\d+) "-" "[^"]*" sid=(\S+) rec=(\S+)$')
rec = defaultdict(int)
for line in open("data/web/access.log"):
    m = pat.match(line.rstrip("\n"))
    if not m:
        raise SystemExit(f"unparsed web log line: {line!r}")
    if m[7] in cand[m[2]] and m[4].startswith("/api/v2/reports/export") and m[5] == "200":
        rec[m[2]] += int(m[8])
found = {u: n for u, n in rec.items() if n > 0}
print("# accounts with exports in suspect sessions:", found, {u: [dev_of[s] for s in cand[u]] for u in found})
assert len(found) == 1, found
(u, n), = found.items()
print(json.dumps({"account": u, "records": n}, separators=(",", ":")))
