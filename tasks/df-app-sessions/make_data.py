"""Generate data/ for df-app-sessions and print the ground-truth answer."""
import json
import os
import random
import shutil
import uuid
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(31337)
UTC = timezone.utc

P0 = datetime(2026, 11, 1, tzinfo=UTC).timestamp()
P1 = datetime(2026, 11, 12, tzinfo=UTC).timestamp()
W0 = datetime(2026, 11, 3, tzinfo=UTC).timestamp()
W1 = datetime(2026, 11, 10, tzinfo=UTC).timestamp()

N3 = {"open": "app_open", "screen": "screen_view", "search": "search", "view": "product_view", "add": "add_to_cart",
      "cstart": "checkout_start", "done": "checkout_complete", "hb": "sdk_heartbeat", "push": "push_received"}
N2 = {"open": "AppOpen", "screen": "ScreenView", "search": "Search", "view": "ProductViewed", "add": "ProductAdded",
      "cstart": "CheckoutStarted", "done": "CheckoutCompleted", "hb": "Heartbeat", "push": "PushReceived"}


def uid():
    return str(uuid.UUID(int=R.getrandbits(128), version=4))


def session_events(start):
    """Return list of (t, kind) for one true session starting at start."""
    kinds = ["open"]
    n = R.randint(3, 22)
    r = R.random()
    flow = "convert" if r < 0.22 else "reverse" if r < 0.30 else "abandon" if r < 0.55 else "browse"
    body = [R.choice(["screen", "screen", "search", "view", "view"]) for _ in range(n)]
    if flow == "convert":
        i = R.randint(1, max(1, n - 3))
        body.insert(i, "add")
        body.insert(R.randint(i + 1, len(body)), "cstart")
        body.append("done")
        if R.random() < 0.3:
            body.append("screen")
    elif flow == "reverse":  # completes a checkout of an earlier cart, then adds something new
        body.insert(R.randint(0, n // 2), "done")
        body.append("add")
    elif flow == "abandon":
        body.insert(R.randint(0, n), "add")
        if R.random() < 0.5:
            body.append("cstart")
    kinds += body
    ev = []
    t = start
    long_gap_done = False
    for k in kinds:
        ev.append((t, k))
        if not long_gap_done and R.random() < 0.06:
            t += R.uniform(27 * 60, 29 * 60)  # long pause, still the same session
            long_gap_done = True
        else:
            t += R.uniform(5, 240)
    return ev


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "batches"))

    devices = []
    for i in range(130):
        did = uid()
        r = R.random()
        if r < 0.65:
            off = R.uniform(-3, 3)
        elif r < 0.88:
            off = R.choice([-1, 1]) * R.choice([3600, 7200, 5 * 3600, 9 * 3600, 5.5 * 3600]) + R.uniform(-90, 90)
        else:
            off = R.choice([-1, 1]) * R.uniform(2, 400) * 86400
        sdk = "2" if R.random() < 0.35 else "3"
        upgrade_at = R.uniform(P0, P1) if sdk == "2" and R.random() < 0.3 else None
        clockfix_at = R.uniform(P0, P1) if abs(off) > 60 and R.random() < 0.3 else None
        devices.append({"id": did, "off": off, "sdk": sdk, "upgrade": upgrade_at, "fix": clockfix_at,
                        "tzoff": R.choice([0, 60, -300, 330, 540, -480, 120])})

    sessions = []  # (device_index, [events])
    for di, d in enumerate(devices):
        t = P0 + R.uniform(0, 86400)
        while t < P1 - 3600:
            ev = session_events(t)
            # follow-up session shortly after the threshold
            sessions.append((di, ev))
            last = ev[-1][0]
            r = R.random()
            if r < 0.25:
                t = last + R.uniform(31 * 60, 33 * 60)
            else:
                t = last + R.expovariate(1 / (14 * 3600))
    # avoid ambiguity at window edges
    sessions = [(di, ev) for di, ev in sessions
                if min(abs(ev[0][0] - W0), abs(ev[0][0] - W1)) > 120 and ev[-1][0] < P1]

    # background heartbeats / pushes after some sessions (bridge gaps if not ignored)
    allev = {di: [] for di in range(len(devices))}
    for di, ev in sessions:
        allev[di].extend(ev)
    for di, ev in sessions:
        if R.random() < 0.5:
            t = ev[-1][0] + R.uniform(600, 1500)
            for _ in range(R.randint(1, 6)):
                allev[di].append((t, "hb"))
                t += R.uniform(600, 1500)
        if R.random() < 0.15:
            allev[di].append((ev[-1][0] + R.uniform(1000, 3000), "push"))
    for di in allev:
        allev[di].sort()

    # ground truth: sessions are separated by > 30 min gaps among user events
    def count(evmap, ignore_sys=True, lo=W0, hi=W1):
        total = 0
        for di, ev in evmap.items():
            user = [(t, k) for t, k in sorted(ev) if not (ignore_sys and k in ("hb", "push"))]
            cur = []
            sess = []
            for t, k in user:
                if cur and t - cur[-1][0] > 1800:
                    sess.append(cur)
                    cur = []
                cur.append((t, k))
            if cur:
                sess.append(cur)
            for s in sess:
                if not (lo <= s[0][0] < hi):
                    continue
                adds = [t for t, k in s if k == "add"]
                if adds and any(k == "done" and t > min(adds) for t, k in s):
                    total += 1
        return total

    # batching
    files = 0
    seqs = {di: 0 for di in range(len(devices))}
    naive_client = {di: [] for di in range(len(devices))}
    naive_retry_late = {di: [] for di in range(len(devices))}
    for di, ev in allev.items():
        d = devices[di]
        i = 0
        while i < len(ev):
            n = R.randint(4, 60)
            chunk = ev[i:i + n]
            i += n
            send = chunk[-1][0] + (R.uniform(1, 300) if R.random() < 0.85 else R.uniform(3600, 30000))
            if i < len(ev):
                send = min(send, ev[i][0] - 0.5) if ev[i][0] - 0.5 > chunk[-1][0] else chunk[-1][0] + 0.2

            def off_at(t):
                return 0.0 if d["fix"] is not None and t >= d["fix"] else d["off"]

            o = off_at(send)
            transit = R.uniform(0.05, 0.8)
            recv = send + transit
            sdk = "3" if d["sdk"] == "3" or (d["upgrade"] is not None and send >= d["upgrade"]) else "2"
            events = []
            for t, k in chunk:
                seqs[di] += 1
                ct = t + o
                naive_client[di].append((ct, k))
                if sdk == "3":
                    events.append({"id": f"{R.getrandbits(64):016x}", "name": N3[k], "timestamp": int(round(ct * 1000)),
                                   "props": {"screen": R.choice(["home", "pdp", "cart", "search"])} if k == "screen" else {}})
                else:
                    events.append({"event": N2[k], "ts": round(ct, 3), "seq": seqs[di]})
            local = datetime.fromtimestamp(send + o, tz=timezone(timedelta(minutes=d["tzoff"])))
            copies = [recv]
            sdk_name = f"ios-3.{R.randint(1, 4)}.{R.randint(0, 9)}"
            if R.random() < 0.07:
                copies.append(recv + R.uniform(60, 3 * 3600))
            for ci, rv in enumerate(copies):
                if sdk == "3":
                    body = {"sdk": sdk_name, "device_id": d["id"],
                            "sent_at": local.isoformat(timespec="milliseconds"),
                            "received_at": datetime.fromtimestamp(rv, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                            "events": events}
                else:
                    body = {"lib": "analytics-android 2.9.1", "anonymousId": d["id"], "sent_at": round(send + o, 3),
                            "received_at": datetime.fromtimestamp(rv, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                            "batch": events}
                day = datetime.fromtimestamp(rv, UTC).strftime("%Y-%m-%d")
                os.makedirs(os.path.join(OUT, "batches", day), exist_ok=True)
                with open(os.path.join(OUT, "batches", day, f"{R.getrandbits(48):012x}.json"), "w") as f:
                    json.dump(body, f, separators=(",", ":"))
                files += 1
                if ci > 0:  # naive: a late retry copy's own received_at is used
                    for t, k in chunk:
                        naive_retry_late[di].append((t + (rv - recv), k))

    ans = count(allev)
    print(f"# devices={len(devices)} sessions={len(sessions)} files={files}")
    print("# naive: device clocks taken as-is:", count(naive_client))
    print("# naive: heartbeats/pushes counted as activity:", count(allev, ignore_sys=False))
    merged = {di: allev[di] + naive_retry_late[di] for di in allev}
    print("# naive: retries kept:", count(merged))
    print(ans)


if __name__ == "__main__":
    main()
