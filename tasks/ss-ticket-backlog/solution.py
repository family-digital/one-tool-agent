"""Reference solution for ss-ticket-backlog: reads data/ only."""
import csv, glob, re
from datetime import datetime, timezone

CUT = datetime(2026, 3, 31, 23, 59, 59, tzinfo=timezone.utc)

merge = {}
for r in csv.DictReader(open("data/accounts.csv")):
    if r["merged_into"]:
        d = datetime.strptime(r["merged_on"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if d <= CUT:
            merge[r["account_id"]] = r["merged_into"]

def owner(a):
    seen = set()
    while a in merge:
        assert a not in seen
        seen.add(a); a = merge[a]
    return a

tally = {}
for path in glob.glob("data/tickets/*.txt"):
    txt = open(path).read()
    head, rest = txt.split("--- activity ---", 1)
    act = rest.split("--- description ---", 1)[0]
    h = dict(re.findall(r"^(\w+): (.*)$", head, re.M))
    tags = [t.strip() for t in h["Tags"].split(",")]
    if "test" in tags:
        continue
    if datetime.fromisoformat(h["Created"]) > CUT:
        continue
    evs = []
    for line in act.strip().splitlines():
        ts, who, what = [x.strip() for x in line.split("|", 2)]
        evs.append((datetime.fromisoformat(ts), what))
    evs.sort(key=lambda e: e[0])
    st, pr, acct = "open", h["Priority"], h["Account"]
    for t, what in evs:
        if t > CUT:
            break
        m = re.match(r"status changed \w+ -> (\w+)$", what)
        if m:
            st = m.group(1); continue
        m = re.match(r"priority changed P\d -> (P\d)$", what)
        if m:
            pr = m.group(1); continue
        if what.startswith("marked as duplicate of"):
            st = "closed"; continue
        m = re.match(r"account changed \S+ -> (\S+)$", what)
        if m:
            acct = m.group(1)
    if st in ("open", "pending", "reopened") and pr in ("P1", "P2"):
        o = owner(acct)
        tally[o] = tally.get(o, 0) + 1

print(",".join(sorted(a for a, c in tally.items() if c >= 4)))
