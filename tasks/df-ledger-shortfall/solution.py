"""Reference solution for df-ledger-shortfall: reads data/ only."""
import glob
import json
from decimal import Decimal

import pandas as pd

EXP = {"JPY": 0}  # ISO 4217 minor-unit exponents differing from 2

# ledger, old export: Berlin wall-clock time, major units with thousands separators
v1 = pd.read_csv("data/ledger/payments_export_2026-09.csv", dtype=str)
v1 = pd.DataFrame({
    "pid": v1["id"].astype(int),
    "created": pd.to_datetime(v1["created"]).dt.tz_localize("Europe/Berlin", ambiguous="raise").dt.tz_convert("UTC"),
    "ccy": v1["currency"].str.upper(),
    "amount": v1["amount"].str.replace(",", "").map(Decimal),
    "captured": v1["status"].eq("captured"),
    "export": 1,
})
# ledger, new export: UTC, minor units
v2 = pd.read_csv("data/ledger/payments_export_2026-10.csv", dtype=str)
ccy2 = v2["currency_code"].str.upper()
v2 = pd.DataFrame({
    "pid": v2["payment_id"].str.removeprefix("pay_").astype(int),
    "created": pd.to_datetime(v2["created_at"], utc=True),
    "ccy": ccy2,
    "amount": [Decimal(int(m)).scaleb(-EXP.get(c, 2)) for m, c in zip(v2["amount_minor"], ccy2)],
    "captured": v2["state"].isin(["SUCCEEDED", "REFUNDED"]),
    "export": 2,
})
led = pd.concat([v1, v2]).sort_values("export").drop_duplicates("pid", keep="last")
led["berlin"] = led["created"].dt.tz_convert("Europe/Berlin")
octo = led[(led["berlin"].dt.year == 2026) & (led["berlin"].dt.month == 10) & led["captured"]].copy()

# processor events, two schemas, deduplicated by event id
seen = {}
for path in sorted(glob.glob("data/processor/*.jsonl")):
    with open(path) as f:
        for line in f:
            e = json.loads(line)
            if "event_id" in e:
                eid, kind, ref, ccy = e["event_id"], e["type"], int(e["merchant_ref"]), e["currency"].upper()
                amt = Decimal(e["amount"])
            else:
                eid, kind, ref, ccy = e["id"], e["kind"], int(e["reference"].removeprefix("pay_")), e["currency"].upper()
                amt = Decimal(int(e["amount_minor"])).scaleb(-EXP.get(ccy, 2))
            seen[eid] = (kind, ref, amt, ccy)
captured = {}
for kind, ref, amt, ccy in seen.values():
    if kind == "capture":
        captured[ref] = captured.get(ref, Decimal(0)) + amt

fx = pd.read_csv("data/fx/eurofxref-hist.csv").dropna(axis=1, how="all")
fx["Date"] = pd.to_datetime(fx["Date"]).dt.date
fx = fx.set_index("Date").sort_index()


def rate(day, ccy):
    sub = fx[fx.index <= day]
    return Decimal(str(sub[ccy].iloc[-1]))


total = Decimal(0)
for _, p in octo.iterrows():
    diff = p["amount"] - captured.get(p["pid"], Decimal(0))
    if diff and p["ccy"] != "EUR":
        diff = diff / rate(p["berlin"].date(), p["ccy"])
    total += diff
print(f"{total.quantize(Decimal('0.01'))}")
