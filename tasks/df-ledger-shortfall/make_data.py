"""Generate data/ for df-ledger-shortfall and print the ground-truth answer."""
import csv
import json
import os
import random
import shutil
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(4711)
BER = ZoneInfo("Europe/Berlin")
UTC = timezone.utc

CCYS = ["EUR", "USD", "GBP", "JPY", "CHF"]
CCY_W = [55, 20, 10, 8, 7]
EXP = {"EUR": 2, "USD": 2, "GBP": 2, "JPY": 0, "CHF": 2}

T0 = datetime(2026, 8, 31, 22, 0, tzinfo=UTC)  # 1 Sep 00:00 Berlin
T1 = datetime(2026, 11, 1, 2, 0, tzinfo=UTC)
V1_END = datetime(2026, 10, 1, 1, 30, tzinfo=UTC)
V2_START = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
V2_END = T1
OCT_START = datetime(2026, 10, 1, 0, 0, tzinfo=BER).astimezone(UTC)
OCT_END = datetime(2026, 11, 1, 0, 0, tzinfo=BER).astimezone(UTC)
# windows where a time-zone or export-boundary mistake changes the month a payment falls in
HOT_WINDOWS = [(datetime(2026, 9, 30, 20, 0, tzinfo=UTC), datetime(2026, 10, 1, 2, 0, tzinfo=UTC)),
               (datetime(2026, 10, 31, 21, 0, tzinfo=UTC), datetime(2026, 11, 1, 1, 0, tzinfo=UTC))]


def money(ccy):
    if ccy == "JPY":
        return Decimal(int(R.lognormvariate(9.3, 0.8)))
    return Decimal(R.lognormvariate(4.3, 0.9)).quantize(Decimal("0.01"))


def fx_table():
    rates = {}
    base = {"USD": 1.162, "JPY": 171.4, "GBP": 0.8671, "CHF": 0.9352}
    d = date(2026, 8, 25)
    cur = dict(base)
    while d <= date(2026, 11, 6):
        if d.weekday() < 5:
            for k in cur:
                cur[k] *= 1 + R.gauss(0, 0.004)
            rates[d] = {k: Decimal(f"{v:.4f}") if k != "JPY" else Decimal(f"{v:.2f}") for k, v in cur.items()}
        d += timedelta(days=1)
    return rates


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    for sub in ("ledger", "processor", "fx"):
        os.makedirs(os.path.join(OUT, sub))

    rates = fx_table()

    # payments
    n = 6200
    span = (T1 - T0).total_seconds()
    times = sorted(T0 + timedelta(seconds=R.random() * span) for _ in range(n))
    # make sure the boundaries are populated
    for base in (OCT_START, OCT_END, datetime(2026, 10, 25, 0, 0, tzinfo=UTC)):
        for _ in range(25):
            times.append(base + timedelta(seconds=R.uniform(-3 * 3600, 3 * 3600)))
    times.sort()
    pays = []
    for i, t in enumerate(times):
        t = t.replace(microsecond=0)
        ccy = R.choices(CCYS, CCY_W)[0]
        r = R.random()
        final = "SUCCEEDED" if r < 0.80 else "REFUNDED" if r < 0.85 else "FAILED" if r < 0.95 else "CANCELED"
        pays.append({"id": 500000 + i * 3 + R.randint(0, 2), "t": t, "ccy": ccy, "amt": money(ccy), "final": final,
                     "cust": f"c{R.randint(1000, 9999)}"})

    # ledger exports
    v1_status = {"SUCCEEDED": "captured", "REFUNDED": "captured", "FAILED": "failed", "CANCELED": "voided"}
    with open(os.path.join(OUT, "ledger", "payments_export_2026-09.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "created", "amount", "currency", "status", "customer_id", "description"])
        for p in pays:
            if p["t"] >= V1_END:
                continue
            st = v1_status[p["final"]]
            if p["t"] >= V2_START and R.random() < 0.45:
                st = "pending"
            amt = f"{p['amt']:,.0f}" if p["ccy"] == "JPY" else f"{p['amt']:,.2f}"
            w.writerow([p["id"], p["t"].astimezone(BER).strftime("%Y-%m-%d %H:%M:%S"), amt, p["ccy"], st,
                        p["cust"], R.choice(["order", "subscription", "top-up", "invoice"])])
    with open(os.path.join(OUT, "ledger", "payments_export_2026-10.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["payment_id", "created_at", "amount_minor", "currency_code", "state", "customer", "memo"])
        for p in pays:
            if not (V2_START <= p["t"] < V2_END):
                continue
            minor = int(p["amt"] * (10 ** EXP[p["ccy"]]))
            w.writerow([f"pay_{p['id']:010d}", p["t"].strftime("%Y-%m-%dT%H:%M:%SZ"), minor, p["ccy"].lower(),
                        p["final"], p["cust"], R.choice(["", "order", "subscription", "top-up"])])

    # processor events
    events = []
    eid = 0
    cases = {}
    for p in pays:
        captured = p["final"] in ("SUCCEEDED", "REFUNDED")
        stl = p["t"] + timedelta(days=R.choice([1, 1, 2, 3]), hours=R.uniform(0, 6))
        caps = []
        if captured:
            r = R.random()
            if any(a <= p["t"] < b for a, b in HOT_WINDOWS) and R.random() < 0.4:
                r = R.uniform(0.94, 1.0)
            if r < 0.90:
                caps = [p["amt"]]; case = "full"
            elif r < 0.94:
                case = "split"
                a = (p["amt"] * Decimal(R.uniform(0.2, 0.8))).quantize(Decimal(1) if p["ccy"] == "JPY" else Decimal("0.01"))
                caps = [a, p["amt"] - a]
            elif r < 0.96:
                case = "split_missing"
                a = (p["amt"] * Decimal(R.uniform(0.2, 0.8))).quantize(Decimal(1) if p["ccy"] == "JPY" else Decimal("0.01"))
                caps = [a]
            else:
                case = "none"
        elif p["final"] == "FAILED" and R.random() < 0.03:
            case = "failed_but_captured"; caps = [p["amt"]]
        else:
            case = "nocap"
        cases[p["id"]] = (case, caps)
        for k, a in enumerate(caps):
            eid += 1
            events.append({"eid": f"evt_{eid:07d}_{R.randint(100, 999)}", "type": "capture", "pid": p["id"], "amt": a,
                           "ccy": p["ccy"], "at": stl + timedelta(hours=30 * k)})
        if p["final"] == "REFUNDED":
            eid += 1
            events.append({"eid": f"evt_{eid:07d}_{R.randint(100, 999)}", "type": "refund", "pid": p["id"], "amt": p["amt"],
                           "ccy": p["ccy"], "at": stl + timedelta(days=R.randint(2, 9))})
        if captured and R.random() < 0.01:
            eid += 1
            events.append({"eid": f"evt_{eid:07d}_{R.randint(100, 999)}", "type": "chargeback", "pid": p["id"], "amt": p["amt"],
                           "ccy": p["ccy"], "at": stl + timedelta(days=R.randint(5, 20))})
        if captured and R.random() < 0.15:
            eid += 1
            fee = (p["amt"] * Decimal("0.014")).quantize(Decimal(1) if p["ccy"] == "JPY" else Decimal("0.01"))
            events.append({"eid": f"evt_{eid:07d}_{R.randint(100, 999)}", "type": "fee_adjustment", "pid": p["id"],
                           "amt": fee, "ccy": p["ccy"], "at": stl})

    SCHEMA_SWITCH = date(2026, 10, 16)
    batches = {}

    def batch_of(at):
        return (at + timedelta(hours=18)).date()

    deliveries = []
    for e in events:
        b = batch_of(e["at"])
        deliveries.append((b, e))
        if R.random() < 0.08:
            deliveries.append((b + timedelta(days=R.randint(1, 3)), e))
    for b, e in deliveries:
        if b > date(2026, 11, 6):
            continue
        if b < SCHEMA_SWITCH:
            rec = {"event_id": e["eid"], "type": e["type"], "merchant_ref": str(e["pid"]),
                   "amount": str(e["amt"]), "currency": e["ccy"], "settled_at": e["at"].strftime("%Y-%m-%dT%H:%M:%SZ")}
        else:
            rec = {"id": e["eid"], "kind": e["type"], "reference": f"pay_{e['pid']:010d}",
                   "amount_minor": int(e["amt"] * (10 ** EXP[e["ccy"]])), "currency": e["ccy"],
                   "settled": int(e["at"].timestamp())}
        batches.setdefault(b, []).append(rec)
    # events beyond the last batch date are simply not delivered yet -> treat as missing in truth
    delivered = {(rec.get("event_id") or rec.get("id")) for recs in batches.values() for rec in recs}
    for b, recs in sorted(batches.items()):
        R.shuffle(recs)
        with open(os.path.join(OUT, "processor", f"settlement_{b.isoformat()}.jsonl"), "w") as f:
            for rec in recs:
                f.write(json.dumps(rec) + "\n")

    with open(os.path.join(OUT, "fx", "eurofxref-hist.csv"), "w") as f:
        f.write("Date,USD,JPY,GBP,CHF,\n")
        for d in sorted(rates, reverse=True):
            r = rates[d]
            f.write(f"{d.isoformat()},{r['USD']},{r['JPY']},{r['GBP']},{r['CHF']},\n")

    by_pid = {}
    for e in events:
        by_pid.setdefault(e["pid"], []).append(e)
    ndeliv = {}
    for b, e in deliveries:
        if b <= date(2026, 11, 6):
            ndeliv[e["eid"]] = ndeliv.get(e["eid"], 0) + 1

    def rate_for(d, ccy):
        while d not in rates:
            d -= timedelta(days=1)
        return rates[d][ccy]

    def total(filter_fn, jpy_div=1, dedup=True, eur_date=lambda p: p["t"].astimezone(BER).date()):
        tot = Decimal(0)
        for p in pays:
            if not filter_fn(p):
                continue
            if p["final"] not in ("SUCCEEDED", "REFUNDED"):
                continue
            amt = p["amt"] / jpy_div if p["ccy"] == "JPY" else p["amt"]
            evs = [e for e in by_pid.get(p["id"], []) if e["type"] == "capture" and e["eid"] in delivered]
            captured = sum((e["amt"] for e in evs), Decimal(0))
            if not dedup:
                captured = sum((e["amt"] * ndeliv[e["eid"]] for e in evs), Decimal(0))
            if p["ccy"] == "JPY":
                captured = captured / jpy_div
            diff = amt - captured
            if p["ccy"] != "EUR":
                diff = diff / rate_for(eur_date(p), p["ccy"])
            tot += diff
        return tot.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    in_oct = lambda p: OCT_START <= p["t"] < OCT_END
    ans = total(in_oct)
    print("# cases:", {c: sum(1 for v in cases.values() if v[0] == c) for c in
                       ("full", "split", "split_missing", "none", "failed_but_captured")})
    print("# naive UTC month:", total(lambda p: datetime(2026, 10, 1, tzinfo=UTC) <= p["t"] < datetime(2026, 11, 1, tzinfo=UTC)))
    print("# naive fixed +02:00:", total(lambda p: datetime(2026, 9, 30, 22, tzinfo=UTC) <= p["t"] < datetime(2026, 10, 31, 22, tzinfo=UTC)))
    print("# naive JPY/100:", total(in_oct, jpy_div=100))
    print("# naive no dedup:", total(in_oct, dedup=False))
    print("# naive v2-only:", total(lambda p: in_oct(p) and p["t"] >= V2_START))
    print(f"{ans}")


if __name__ == "__main__":
    main()
