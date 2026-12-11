"""Reference solution for df-app-sessions: reads data/ only."""
import glob
import json
from datetime import datetime, timezone

ADD = {"add_to_cart", "ProductAdded"}
DONE = {"checkout_complete", "CheckoutCompleted"}
SYSTEM = {"sdk_heartbeat", "push_received", "Heartbeat", "PushReceived"}


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


best = {}  # event key -> (received, corrected time, device, name)
for path in glob.glob("data/batches/*/*.json"):
    with open(path) as f:
        b = json.load(f)
    recv = iso(b["received_at"])
    if "device_id" in b:  # SDK 3
        dev, sent = b["device_id"], iso(b["sent_at"])
        evs = [(("id", e["id"]), e["timestamp"] / 1000, e["name"]) for e in b["events"]]
    else:  # SDK 2
        dev, sent = b["anonymousId"], float(b["sent_at"])
        evs = [(("seq", dev, e["seq"]), float(e["ts"]), e["event"]) for e in b["batch"]]
    for key, ct, name in evs:
        t = recv - (sent - ct)
        if key not in best or recv < best[key][0]:
            best[key] = (recv, t, dev, name)

per_dev = {}
for recv, t, dev, name in best.values():
    if name not in SYSTEM:
        per_dev.setdefault(dev, []).append((t, name))

lo = datetime(2026, 11, 3, tzinfo=timezone.utc).timestamp()
hi = datetime(2026, 11, 10, tzinfo=timezone.utc).timestamp()
count = 0
for dev, ev in per_dev.items():
    ev.sort()
    sessions, cur = [], []
    for t, name in ev:
        if cur and t - cur[-1][0] > 1800:
            sessions.append(cur)
            cur = []
        cur.append((t, name))
    sessions.append(cur)
    for s in sessions:
        if not lo <= s[0][0] < hi:
            continue
        adds = [t for t, n in s if n in ADD]
        if adds and any(n in DONE and t > min(adds) for t, n in s):
            count += 1
print(count)
