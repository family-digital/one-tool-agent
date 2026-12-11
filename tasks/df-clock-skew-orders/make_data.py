"""Generate data/ for df-clock-skew-orders and print the ground-truth answer."""
import json
import os
import random
import shutil
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(8086)
UTC = timezone.utc
BER = ZoneInfo("Europe/Berlin")

T0 = datetime(2026, 11, 17, 8, 0, tzinfo=UTC).timestamp()
T1 = T0 + 6 * 3600
STEP_AT = T0 + 2 * 3600 + 41 * 60 + 17.3  # pay-2 clock is stepped by NTP here

ORD = ["orders-1", "orders-2", "orders-3"]
PAY = ["pay-1", "pay-2", "pay-3"]


def off(host, t):
    if host == "orders-1":
        return 0.843
    if host == "orders-2":
        return -1.372
    if host == "orders-3":
        return -0.31 + 90e-6 * (t - T0)
    if host == "pay-1":
        return 2.214
    if host == "pay-2":
        return 2.902 if t < STEP_AT else 0.041
    if host == "pay-3":
        return -0.968
    raise KeyError(host)


def fmt_host(host, t):
    """Format true time t as host `host` would log it."""
    lt = t + off(host, t)
    if host.startswith("orders"):
        return round(lt, 6)
    if host == "pay-3":
        d = datetime.fromtimestamp(lt, UTC).astimezone(BER).replace(tzinfo=None)
        return d.strftime("%Y-%m-%d %H:%M:%S,") + f"{d.microsecond // 1000:03d}"
    return datetime.fromtimestamp(lt, UTC).isoformat(timespec="microseconds")


gw_lines = []  # (t1, line)
host_recs = {h: [] for h in ORD + PAY}


def rid():
    return f"{R.getrandbits(48):012x}"


def routed(host, t1, method, path, status, payload):
    """Simulate one request through the gateway; returns the true time the host logged it."""
    d1 = R.uniform(0.0003, 0.002)
    proc = R.lognormvariate(-5.0, 0.7) if R.random() > 0.01 else R.uniform(0.1, 0.4)
    d2 = R.uniform(0.0003, 0.002)
    tlog = t1 + d1 + R.uniform(0.0, 1.0) * proc
    t4 = t1 + d1 + proc + d2
    r = rid()
    gw = R.choice(["gw-a", "gw-b"])
    ts = datetime.fromtimestamp(t1, UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    gw_lines.append((gw, t1, f"{ts} {gw} {r} {method} {path} -> {host} {status} {(t4 - t1) * 1000:.1f}ms"))
    host_recs[host].append((tlog, r, payload))
    return tlog


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "gateway"))
    os.makedirs(os.path.join(OUT, "hosts"))

    # background read traffic that every host answers
    for h in ORD + PAY:
        t = T0 + R.uniform(0, 5)
        while t < T1:
            oid = f"O-{R.randint(100000, 199999)}"
            if h.startswith("orders"):
                routed(h, t, "GET", f"/v1/orders/{oid}", 200, {"evt": "order.read", "order": oid})
            else:
                routed(h, t, "GET", f"/v1/payments/{oid}", 200, {"evt": "payment.read", "order": oid})
            t += R.expovariate(1 / 9.0)

    orders = []
    t = T0 + 30
    n = 100000
    truth = set()
    kinds = {}
    while t < T1 - 600:
        n += R.randint(1, 7)
        oid = f"O-{n}"
        oh = R.choice(ORD)
        created = routed(oh, t, "POST", "/v1/orders", 201, {"evt": "order.created", "order": oid})
        ph = R.choice(PAY)
        # charge attempts
        tc = created + R.uniform(3, 40)
        attempts = []
        r = R.random()
        if r < 0.10:
            attempts.append((tc, "error"))
            tc += R.uniform(1, 5)
            attempts.append((tc, "ok"))
        elif r < 0.18:
            attempts.append((tc, "declined"))
        else:
            attempts.append((tc, "ok"))
        ok_t = next((a for a, res in attempts if res == "ok"), None)
        # cancellation scenario
        r = R.random()
        cancel_t = None
        kind = "none"
        if r < 0.17:
            kind = "late"
            cancel_t = attempts[-1][0] + R.uniform(60, 1800)
        elif r < 0.20:
            kind = "early"
            cancel_t = created + R.uniform(0.5, 2.5)
        elif r < 0.30:
            kind = "close"
            anchor = attempts[-1][0]
            g = R.choice([-1, 1]) * R.uniform(0.25, 2.6)
            if ph == "pay-2" and abs(anchor - STEP_AT) < 240:
                g = R.choice([-1, 1]) * R.uniform(3.5, 5.0)
            cancel_t = anchor + g
        if cancel_t is not None and cancel_t <= created + 0.3:
            cancel_t = created + 0.3
        cancel_ok = None
        if cancel_t is not None:
            if R.random() < 0.2:  # a failed attempt first, retried by the client
                t_fail = cancel_t - R.uniform(0.4, 3.0)
                if t_fail > created + 0.1:
                    routed(oh, t_fail, "POST", f"/v1/orders/{oid}/cancel", 503,
                           {"evt": "order.cancel", "order": oid, "result": "error"})
            # the host logs a moment after the request is forwarded; target cancel_t for the log time
            cancel_ok = routed(oh, cancel_t - 0.002, "POST", f"/v1/orders/{oid}/cancel", 200,
                               {"evt": "order.cancel", "order": oid, "result": "cancelled"})
            if R.random() < 0.1:
                routed(oh, cancel_t + R.uniform(0.5, 4), "POST", f"/v1/orders/{oid}/cancel", 409,
                       {"evt": "order.cancel", "order": oid, "result": "already_cancelled"})
        for a, res in attempts:
            payload = {"event": "charge", "order": oid, "result": res, "attempt": attempts.index((a, res)) + 1,
                       "amount_cents": R.randint(500, 40000)}
            host_recs[ph].append((a, None, payload))
            if R.random() < 0.04:  # log shipper duplicated the line
                host_recs[ph].append((a, None, payload))
        if cancel_ok is not None and ok_t is not None and ok_t > cancel_ok:
            truth.add(oid)
        if cancel_ok is not None and ok_t is not None:
            kinds[oid] = (kind, ph, oh, ok_t - cancel_ok, ok_t, cancel_ok)
        orders.append(oid)
        t += R.expovariate(1 / 9.0)

    # write gateway
    for gw in ("gw-a", "gw-b"):
        lines = sorted((t, l) for g, t, l in gw_lines if g == gw)
        with open(os.path.join(OUT, "gateway", f"{gw}.log"), "w") as f:
            f.write("\n".join(l for _, l in lines) + "\n")

    # write hosts
    for h, recs in host_recs.items():
        recs.sort(key=lambda x: x[0])
        if h == "pay-3":
            with open(os.path.join(OUT, "hosts", f"{h}.log"), "w") as f:
                for t, r, p in recs:
                    if p.get("event") == "charge":
                        f.write(f"{fmt_host(h, t)} INFO  worker charge order={p['order']} attempt={p['attempt']} "
                                f"result={p['result']} amount_cents={p['amount_cents']}\n")
                    else:
                        f.write(f"{fmt_host(h, t)} DEBUG http GET /v1/payments/{p['order']} req={r} status=200\n")
        elif h.startswith("pay"):
            with open(os.path.join(OUT, "hosts", f"{h}.jsonl"), "w") as f:
                for t, r, p in recs:
                    rec = {"time": fmt_host(h, t), "host": h}
                    if r:
                        rec["request_id"] = r
                    rec.update(p)
                    f.write(json.dumps(rec) + "\n")
        else:
            with open(os.path.join(OUT, "hosts", f"{h}.jsonl"), "w") as f:
                for t, r, p in recs:
                    f.write(json.dumps({"ts": fmt_host(h, t), "lvl": "INFO", "req": r, **p}) + "\n")

    # naive variants
    def classify(est):
        out = set()
        for oid, (kind, ph, oh, gap, ok_t, c_t) in kinds.items():
            if est(ph, ok_t) > est(oh, c_t):
                out.add(oid)
        return out

    def raw(h, t):  # host clock read as UTC (pay-3 local time read as UTC too)
        e = t + off(h, t)
        if h == "pay-3":
            e += 3600
        return e

    def raw_tz(h, t):  # host clock read with the right time zone but no skew correction
        return t + off(h, t)

    def const_off(h, t):  # one constant offset per host (the 6 h average)
        mean = sum(off(h, T0 + k * 60) for k in range(360)) / 360
        return t + off(h, t) - mean

    print(f"# orders={len(orders)} candidates={len(kinds)} answer size={len(truth)}")
    for name, fn in (("raw", raw), ("raw, tz right", raw_tz), ("constant offset per host", const_off)):
        s = classify(fn)
        print(f"# naive {name}: size={len(s)} missing={len(truth - s)} extra={len(s - truth)}")
    print(",".join(sorted(truth)))


if __name__ == "__main__":
    main()
