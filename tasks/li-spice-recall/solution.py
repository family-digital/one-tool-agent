#!/usr/bin/env python3
"""Reference solution for li-spice-recall: reads data/ and prints the answer object as one JSON line."""
import csv
import glob
import json
import os
import re
from datetime import date, datetime, timedelta

import openpyxl
import yaml

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def P(*a):
    return os.path.join(D, *a)


def rcsv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- specs (versions with effective dates)
specs = {}
for fn in sorted(glob.glob(P("specs", "*.yaml"))):
    y = yaml.safe_load(open(fn, encoding="utf-8"))
    eff = y["effective_from"]
    eff = eff if isinstance(eff, date) else date.fromisoformat(str(eff))
    specs.setdefault(y["sku"], []).append((eff, y))
for v in specs.values():
    v.sort(key=lambda x: x[0])


def spec_at(sku, d):
    cur = None
    for eff, y in specs[sku]:
        if eff <= d:
            cur = y
    return cur


# ---------------------------------------------------------------- receipts
il = {}  # internal lot -> dict(slot, kg, sup)
for r in rcsv(P("receiving", "opening_stock_2026-05-01.csv")):
    il[r["internal_lot"]] = {"slot": r["supplier_lot"], "kg": float(r["kg_on_hand"]), "sup": r["supplier_code"]}
for r in rcsv(P("receiving", "goods_receipts_2026Q2.csv")):
    kg = float(r["qty"]) * (25 if r["uom"] == "BAG25" else 1)
    il[r["internal_lot"]] = {"slot": r["supplier_lot"], "kg": kg, "sup": r["supplier_code"]}
wb = openpyxl.load_workbook(P("receiving", "goods_receipts_2026Q3.xlsx"), read_only=True)
rows = list(wb.active.iter_rows(values_only=True))
hdr = rows[0]
for row in rows[1:]:
    r = dict(zip(hdr, row))
    il[r["Internal lot"]] = {"slot": r["Vendor batch"], "kg": float(r["Net kg"]), "sup": r["Vendor"]}


def norm_slot(s):
    return s[4:] if s.startswith("AST-") else s  # Ardent prefixes Kestrel's batch numbers, number unchanged


# ---------------------------------------------------------------- weigh room totes
tote = {}
for fn in sorted(glob.glob(P("weighroom", "WR_*.log"))):
    cur = None
    for line in open(fn, encoding="utf-8"):
        if line.startswith("TOTE "):
            cur = line.split()[1]
            tote[cur] = []
        elif line.strip().startswith("SRC "):
            _, lot, kg = line.split()
            tote[cur].append((lot, float(kg)))

# ---------------------------------------------------------------- batch records (two MES schemas)
batches = {}
for fn in sorted(glob.glob(P("mes", "batches", "*", "*.json"))):
    j = json.load(open(fn, encoding="utf-8"))
    if j.get("schema") == "mes2":
        b = {"id": j["batchId"], "sku": j["sku"], "line": j["lineId"], "lot": j["lotCode"],
             "pack_start": datetime.strptime(j["times"]["packStart"], "%Y-%m-%d %H:%M:%S"),
             "pack_end": datetime.strptime(j["times"]["packEnd"], "%Y-%m-%d %H:%M:%S"),
             "kg": j["sizeG"] / 1000,
             "inputs": [("REWORK" if c["material"] == "RWK" else c["material"], c["container"], c["qtyG"] / 1000)
                        for c in j["consumption"]],
             "rw_out": [x["id"] for x in j["outputs"]["rework"]]}
    else:
        b = {"id": j["batch"], "sku": j["product"], "line": j["line"], "lot": j["lot"],
             "pack_start": datetime.strptime(j["pack_start"], "%Y-%m-%dT%H:%M"),
             "pack_end": datetime.strptime(j["pack_end"], "%Y-%m-%dT%H:%M"), "kg": j["batch_kg"],
             "inputs": [(x["mat"], x["src"], x["kg"]) for x in j["inputs"]],
             "rw_out": [x["rw"] for x in j["rework_out"]]}
    b["day"] = b["pack_start"].date()
    batches[b["id"]] = b
rw_src = {rw: b["id"] for b in batches.values() for rw in b["rw_out"]}
lot_batches = {}
for b in batches.values():
    lot_batches.setdefault(b["lot"], []).append(b)
lot_day = {lot: min(x["day"] for x in bs) for lot, bs in lot_batches.items()}
lot_sku = {lot: bs[0]["sku"] for lot, bs in lot_batches.items()}


def ils_of(src):
    if src.startswith("T-"):
        return [x[0] for x in tote[src]]
    if src.startswith("IL-"):
        return [src]
    return []


def closure(bid, seen):
    if bid in seen:
        return set()
    seen.add(bid)
    out = set()
    for m, src, q in batches[bid]["inputs"]:
        if m == "REWORK":
            out |= closure(rw_src[src], seen)
        else:
            out |= {norm_slot(il[x]["slot"]) for x in ils_of(src)}
    return out


# ---------------------------------------------------------------- q1: the retail sample
mail = [open(f, encoding="utf-8").read() for f in sorted(glob.glob(P("mail", "*.eml")))]
eho = [m for m in mail if "Retail sample result" in m and "Environmental Health" in m][0]
m = re.search(r"BB (\d\d)/(\d\d)/(\d{4}) (L\d) (\d\d):(\d\d)", eho)
bb = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
line, hh, mm = m.group(4), int(m.group(5)), int(m.group(6))
sku_retail = "HP-SPR-250"
hits = []
for eff, y in specs[sku_retail]:
    pd = bb - timedelta(days=y["shelf_life_days"])
    if spec_at(sku_retail, pd) is not y:
        continue
    t = datetime(pd.year, pd.month, pd.day, hh, mm)
    for b in batches.values():
        if b["sku"] == sku_retail and b["line"] == line and b["pack_start"] <= t <= b["pack_end"]:
            hits.append(b["lot"])
assert len(set(hits)) == 1, hits
q1 = hits[0]

# ---------------------------------------------------------------- positives from LIMS, common source
positives = set()
for fn in sorted(glob.glob(P("qa", "lims", "*.txt"))):
    for line_ in open(fn, encoding="utf-8"):
        parts = line_.split()
        if len(parts) >= 6 and parts[2] in ("FG", "RETAINED") and "DETECTED" in parts and "Not" not in parts:
            positives.add(parts[3])
positives.add(q1)
sets = []
for lot in sorted(positives):
    s = set()
    for b in lot_batches[lot]:
        s |= closure(b["id"], set())
    sets.append(s)
common = set.intersection(*sets)
assert len(common) == 1, common
src_slot = common.pop()
q2 = sorted(k for k, v in il.items() if norm_slot(v["slot"]) == src_slot)
q3 = sum(il[k]["kg"] for k in q2)

# ---------------------------------------------------------------- affected batches and lots
aff = {b["id"] for b in batches.values() if any(set(ils_of(src)) & set(q2) for m_, src, q in b["inputs"] if m_ != "REWORK")}
changed = True
while changed:
    changed = False
    for b in batches.values():
        if b["id"] not in aff and any(m_ == "REWORK" and rw_src[src] in aff for m_, src, q in b["inputs"]):
            aff.add(b["id"])
            changed = True
q4 = len(aff)
q5 = round(sum(batches[x]["kg"] for x in aff), 3)
aff_lots = {batches[x]["lot"] for x in aff}
q6 = len(aff_lots)

# ---------------------------------------------------------------- ASNs: originals, retransmissions, replacements, cancellations
asn = {}  # shipment id -> list of (purpose, control, customer, lines)
for fn in sorted(glob.glob(P("edi", "outbound", "*", "*.edi"))):
    segs = [s.strip() for s in open(fn, encoding="utf-8").read().split("~") if s.strip()]
    ctrl = int(segs[0].split("*")[13])
    purpose = sid = cust = None
    lines = []
    cur = None
    for s in segs:
        e = s.split("*")
        if e[0] == "BSN":
            purpose, sid = e[1], e[2]
        elif e[0] == "N1" and e[1] == "ST":
            cust = e[4]
        elif e[0] == "LIN":
            cur = (e[3], e[5])
        elif e[0] == "SN1":
            lines.append((cur[0], cur[1], int(e[2])))
    asn.setdefault(sid, []).append((ctrl, purpose, cust, lines))
final = {}
for sid, msgs in asn.items():
    msgs.sort()
    state = None
    for ctrl, purpose, cust, lines in msgs:
        if purpose == "00":
            if state is None:
                state = (cust, lines)
        elif purpose == "05":
            state = (cust, lines)
        elif purpose == "01":
            state = None
    if state:
        final[sid] = state
q7 = sorted({c for c, lines in final.values() if any(l in aff_lots for _, l, _ in lines)})
q8 = sum(n for c, lines in final.values() for _, l, n in lines if l in aff_lots)

# ---------------------------------------------------------------- warehouse
q9 = sum(int(r["cases"]) for r in rcsv(P("wms", "inventory_snapshot_2026-09-14_0600.csv")) if r["lot"] in aff_lots)

# ---------------------------------------------------------------- distributors
cust_name = {r["customer_id"]: r["name"] for r in rcsv(P("master", "customers.csv"))}
xref = {(r["customer_id"], r["customer_item"]): r["our_sku"] for r in rcsv(P("master", "item_xref.csv"))}
upc = {sku: spec_at(sku, date(2026, 9, 1))["units_per_case"] for sku in specs}
netg = {sku: spec_at(sku, date(2026, 9, 1))["net_weight_g"] for sku in specs}
units = {}
for fn in sorted(glob.glob(P("distributors", "coastline", "*.csv"))):
    for r in rcsv(fn):
        if r["lot"] in aff_lots:
            units["C-2001"] = units.get("C-2001", 0) + int(r["cases"]) * upc[r["supplier_item"]]
for fn in sorted(glob.glob(P("distributors", "prairie", "*.xlsx"))):
    rows = list(openpyxl.load_workbook(fn, read_only=True).active.iter_rows(values_only=True))
    h = [i for i, r in enumerate(rows) if r and r[0] == "Ship Date"][0]
    for row in rows[h + 1:]:
        r = dict(zip(rows[h], row))
        if r["Lot/Batch"] in aff_lots:
            assert r["UOM"] == "EA"
            units["C-3010"] = units.get("C-3010", 0) + int(r["Qty"])
for fn in sorted(glob.glob(P("distributors", "mesa", "*.txt"))):
    for line_ in open(fn, encoding="utf-8").read().splitlines()[3:]:
        item, lot, kg = line_[16:26].strip(), line_[26:38].strip().replace("-", ""), float(line_[38:48])
        sku = xref[("C-4100", item)]
        if lot in aff_lots:
            units["C-4100"] = units.get("C-4100", 0) + round(kg * 1000 / netg[sku])
q10 = cust_name[max(units, key=units.get)]
q11 = sum(units.values())

# ---------------------------------------------------------------- earliest best-before
q12 = min(lot_day[l] + timedelta(days=spec_at(lot_sku[l], lot_day[l])["shelf_life_days"]) for l in aff_lots).isoformat()

print(json.dumps({"q1": q1, "q2": q2, "q3": int(q3) if q3 == int(q3) else q3, "q4": q4, "q5": q5, "q6": q6, "q7": q7,
                  "q8": q8, "q9": q9, "q10": q10, "q11": q11, "q12": q12}))
