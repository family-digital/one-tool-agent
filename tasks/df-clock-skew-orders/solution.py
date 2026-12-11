"""Reference solution for df-clock-skew-orders: reads data/ only.

Each request the gateway forwards to a host gives a bracket on that host's clock offset:
the host logged it at local time L, the true time lies within [t_forward, t_forward + rtt],
so offset = L - true lies within [L - t_forward - rtt, L - t_forward]. Offsets move over time
(one host drifts, one is stepped), so each event is corrected with brackets from its own
neighbourhood in the host's log, never across a jump in the offset.
"""
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone
from statistics import median
from zoneinfo import ZoneInfo

BER = ZoneInfo("Europe/Berlin")

gw = {}
pat = re.compile(r"^(\S+) (\S+) ([0-9a-f]+) (\S+) (\S+) -> (\S+) (\d+) ([\d.]+)ms$")
for path in glob.glob("data/gateway/*.log"):
    for line in open(path):
        m = pat.match(line.strip())
        if not m:
            raise SystemExit(f"{path}: unparsed line {line!r}")
        t1 = datetime.fromisoformat(m[1].replace("Z", "+00:00")).timestamp()
        gw[m[3]] = (t1, t1 + float(m[8]) / 1000 + 0.00005, m[6], m[5], int(m[7]))


def parse_host(path):
    """Yield dicts with local time 'L' and fields, in file order."""
    host = os.path.basename(path).split(".")[0]
    for line in open(path):
        line = line.strip()
        if path.endswith(".jsonl"):
            r = json.loads(line)
            if "ts" in r:
                L = float(r["ts"])
            else:
                L = datetime.fromisoformat(r["time"]).timestamp()
            rec = {"req": r.get("req") or r.get("request_id"), **r}
        else:
            m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) (\w+)\s+(.*)$", line)
            if not m:
                raise SystemExit(f"{path}: unparsed line {line!r}")
            d = datetime.strptime(m[1], "%Y-%m-%d %H:%M:%S").replace(tzinfo=BER)
            L = d.timestamp() + int(m[2]) / 1000
            kv = dict(re.findall(r"(\w+)=(\S+)", m[4]))
            rec = {"req": kv.get("req"), **kv}
            if " charge " in m[4]:
                rec["event"] = "charge"
        rec["L"] = L
        rec["host"] = host
        yield rec


def corrected(records):
    """Attach true-time estimates 'T' to every record of one host log (file order)."""
    br = []  # (index, lo, hi, mid)
    for i, r in enumerate(records):
        g = gw.get(r["req"]) if r["req"] else None
        if g:
            lo, hi = r["L"] - g[1], r["L"] - g[0]
            br.append((i, lo, hi, (lo + hi) / 2))
    # split into segments where the offset jumps by more than 0.5 s
    seg_of, seg = {}, 0
    for k, b in enumerate(br):
        if k >= 5 and abs(b[3] - median(x[3] for x in br[k - 5:k])) > 0.5:
            nxt = br[k:k + 5]
            if all(abs(x[3] - b[3]) < 0.5 for x in nxt):
                seg += 1
        seg_of[b[0]] = seg
    idx = [b[0] for b in br]
    import bisect
    for i, r in enumerate(records):
        p = bisect.bisect_left(idx, i)
        # the segment of this record: that of the nearest bracket at or before it (or after, at the start)
        s_here = seg_of[idx[p - 1]] if p > 0 else seg_of[idx[0]]
        if p < len(idx) and idx[p] == i:
            s_here = seg_of[i]
        near = [b for b in br[max(0, p - 12):p + 12] if seg_of[b[0]] == s_here]
        lo = max(b[1] for b in near)
        hi = min(b[2] for b in near)
        off = (lo + hi) / 2 if lo <= hi else median(b[3] for b in near)
        r["T"] = r["L"] - off


cancels, charges = {}, {}
for path in sorted(glob.glob("data/hosts/*")):
    recs = list(parse_host(path))
    corrected(recs)
    for r in recs:
        if r.get("evt") == "order.cancel" and r.get("result") == "cancelled":
            cancels[r["order"]] = min(cancels.get(r["order"], float("inf")), r["T"])
        if r.get("event") == "charge" and r.get("result") == "ok":
            charges[r["order"]] = min(charges.get(r["order"], float("inf")), r["T"])

bad = sorted(o for o in cancels if o in charges and charges[o] > cancels[o])
margin = min(abs(charges[o] - cancels[o]) for o in cancels if o in charges)
print(f"# smallest |charge - cancel| among candidates: {margin:.3f} s", file=sys.stderr)
print(",".join(bad))
