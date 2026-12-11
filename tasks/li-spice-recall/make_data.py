#!/usr/bin/env python3
"""Write data/ for li-spice-recall from scratch, next to this file.

Deterministic (fixed seeds, string-seeded per-object RNGs, no wall clock). The ground truth comes from the simulation
state and is printed as the last line (one JSON object); the line before it holds the answers of the main wrong paths.
"""
import csv
import io
import json
import os
import random
import re
import shutil
import zipfile
from datetime import date, datetime, timedelta

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")


def write(path, text):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def write_bytes(path, data):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)


def save_xlsx(wb, path):
    fixed = datetime(2026, 9, 14, 9, 0, 0)
    wb.properties.created = fixed
    wb.properties.modified = fixed
    buf = io.BytesIO()
    wb.save(buf)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in src.namelist():
            data = src.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb"<dcterms:modified([^>]*)>[^<]*<", rb"<dcterms:modified\1>2026-09-14T09:00:00Z<", data)
                data = re.sub(rb"<dcterms:created([^>]*)>[^<]*<", rb"<dcterms:created\1>2026-09-14T09:00:00Z<", data)
            info = zipfile.ZipInfo(name, date_time=(2026, 9, 14, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    write_bytes(path, out.getvalue())


def csv_text(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def rng(*key):
    return random.Random("|".join(str(k) for k in key))


START, END = date(2026, 5, 4), date(2026, 8, 28)
HOLIDAYS = {date(2026, 5, 25)}
SHIP_END, CUTOFF, SNAPSHOT = date(2026, 9, 11), date(2026, 9, 12), date(2026, 9, 14)
MES_V2 = date(2026, 7, 20)
SPEC_V4 = date(2026, 7, 1)
P_DATES = (date(2026, 5, 26), date(2026, 7, 2))
P_SLOT = "260514-2"


def days(a, b):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


WORKDAYS = [d for d in days(START, END) if d.weekday() < 5 and d not in HOLIDAYS]

MATS = {"PAP": "Smoked paprika", "PAS": "Sweet paprika", "GAR": "Garlic powder", "ONI": "Onion powder",
        "SAL": "Fine salt", "PEP": "Black pepper ground", "CUM": "Cumin ground", "CHI": "Chilli powder",
        "ORE": "Oregano rubbed", "BAS": "Basil rubbed", "THY": "Thyme rubbed", "SUG": "Light brown sugar",
        "COR": "Coriander ground", "TUR": "Turmeric ground", "MUS": "Mustard flour", "DEX": "Dextrose",
        "CIT": "Citric acid", "SIL": "Silicon dioxide", "FEN": "Fennel seed ground", "PAR": "Parsley flakes"}
MAJOR = {"PAP", "PAS", "GAR", "ONI", "SAL", "SUG", "CHI", "CUM", "PEP"}  # sieved into totes in the weigh room
SUPPLIERS = {"SUP-002": "Saltcote Minerals Ltd", "SUP-003": "Fenland Sugar Co", "SUP-007": "Morrow Botanicals",
             "SUP-011": "Malabar Trading House", "SUP-014": "Kestrel Spice Co.", "SUP-019": "Anhui Fresh Dehydrates",
             "SUP-022": "Valdes Pimenton SL", "SUP-025": "Egeo Herbs SA", "SUP-026": "Ridley Mustard Mills",
             "SUP-027": "Corbel Food Ingredients", "SUP-030": "Rio Grande Chile Co", "SUP-031": "Ardent Spice Traders Ltd"}
MAT_SUP = {"PAP": ["SUP-014", "SUP-022"], "PAS": ["SUP-022"], "GAR": ["SUP-007", "SUP-019"], "ONI": ["SUP-019"],
           "SAL": ["SUP-002"], "PEP": ["SUP-011"], "CUM": ["SUP-011"], "CHI": ["SUP-022", "SUP-030"],
           "ORE": ["SUP-025"], "BAS": ["SUP-025"], "THY": ["SUP-025"], "SUG": ["SUP-003"], "COR": ["SUP-011"],
           "TUR": ["SUP-011"], "MUS": ["SUP-026"], "DEX": ["SUP-003"], "CIT": ["SUP-027"], "SIL": ["SUP-027"],
           "FEN": ["SUP-011"], "PAR": ["SUP-025"]}

# sku: name, net g, units/case, recipe %, lines, batch kg, shelf life (days)
PRODUCTS = {
    "HP-SPR-250": ("Smoky Paprika Rub 250 g", 250, 12, {"PAP": 35, "SUG": 25, "SAL": 20, "GAR": 8, "ONI": 6, "PEP": 4, "MUS": 2}, ["L2", "L4"], 600, 540),
    "HP-BBQ-500": ("BBQ Dry Rub 500 g", 500, 6, {"SUG": 30, "SAL": 22, "PAP": 18, "GAR": 8, "ONI": 8, "PEP": 6, "CHI": 5, "MUS": 3}, ["L2", "L4"], 800, 540),
    "HP-CAJ-100": ("Cajun Blend 100 g", 100, 24, {"PAS": 30, "SAL": 20, "GAR": 15, "ONI": 10, "PEP": 10, "CHI": 8, "THY": 4, "ORE": 3}, ["L1", "L4"], 400, 720),
    "HP-TAC-040": ("Taco Seasoning 40 g sachet", 40, 48, {"CHI": 25, "SAL": 20, "CUM": 15, "ONI": 12, "PAS": 10, "GAR": 8, "ORE": 4, "DEX": 4, "SIL": 2}, ["L3"], 300, 540),
    "HP-CHL-250": ("Chilli Con Carne Mix 250 g", 250, 12, {"CHI": 30, "CUM": 18, "ONI": 14, "SAL": 14, "GAR": 10, "PAP": 8, "ORE": 4, "SIL": 2}, ["L3"], 500, 540),
    "HP-GAR-150": ("Garlic Pepper 150 g", 150, 12, {"GAR": 45, "PEP": 30, "SAL": 20, "PAR": 3, "SIL": 2}, ["L4"], 400, 720),
    "HP-ITL-100": ("Italian Herb Blend 100 g", 100, 24, {"ORE": 35, "BAS": 30, "THY": 15, "PAR": 10, "FEN": 5, "GAR": 5}, ["L4"], 300, 720),
    "HP-CUR-250": ("Mild Curry Powder 250 g", 250, 12, {"COR": 35, "TUR": 20, "CUM": 15, "FEN": 8, "PAS": 8, "GAR": 6, "MUS": 4, "SAL": 4}, ["L2"], 600, 540),
    "HP-SAL-1KG": ("Seasoned Salt 1 kg catering", 1000, 6, {"SAL": 70, "ONI": 8, "GAR": 8, "PAS": 8, "PEP": 4, "SIL": 2}, ["L1"], 1000, 900),
    "HP-STK-250": ("Steak Rub 250 g", 250, 12, {"PEP": 30, "SAL": 25, "GAR": 15, "PAP": 12, "ONI": 10, "COR": 5, "MUS": 3}, ["L2"], 600, 540),
    "HP-PIZ-080": ("Pizza Topping Herbs 80 g", 80, 24, {"ORE": 50, "BAS": 25, "PAR": 15, "THY": 10}, ["L3"], 300, 540),
    "HP-MEX-1KG": ("Mexican Blend 1 kg catering", 1000, 6, {"CHI": 30, "CUM": 20, "PAP": 10, "SAL": 15, "ONI": 10, "GAR": 8, "ORE": 4, "CIT": 2, "SIL": 1}, ["L1"], 1000, 540),
}
for _sku, _p in PRODUCTS.items():
    assert sum(_p[3].values()) == 100, _sku
RATE = {"L1": 900, "L2": 520, "L3": 260, "L4": 450}  # kg packed per hour
LINE_SKUS = {ln: [s for s, p in PRODUCTS.items() if ln in p[4]] for ln in RATE}
COMPAT = {"HP-TAC-040": ["HP-TAC-040", "HP-CHL-250", "HP-MEX-1KG"], "HP-CHL-250": ["HP-CHL-250", "HP-TAC-040"],
          "HP-MEX-1KG": ["HP-MEX-1KG", "HP-TAC-040"], "HP-SPR-250": ["HP-SPR-250", "HP-BBQ-500"],
          "HP-BBQ-500": ["HP-BBQ-500", "HP-SPR-250"], "HP-STK-250": ["HP-STK-250"], "HP-CAJ-100": ["HP-CAJ-100"],
          "HP-GAR-150": ["HP-GAR-150"], "HP-ITL-100": ["HP-ITL-100", "HP-PIZ-080"],
          "HP-PIZ-080": ["HP-PIZ-080", "HP-ITL-100"], "HP-CUR-250": ["HP-CUR-250"], "HP-SAL-1KG": ["HP-SAL-1KG"]}


def shelf_life(sku, d):
    if sku == "HP-SPR-250":
        return 450 if d >= SPEC_V4 else 540
    return PRODUCTS[sku][6]


# ----------------------------------------------------------------------------------------------------------------
# Production simulation
# ----------------------------------------------------------------------------------------------------------------
def simulate(seed, force_out=None, force_in=None):
    """force_out: batch id -> grams diverted to a reserved rework; force_in: batch id -> (source batch id, grams)."""
    force_out = force_out or {}
    force_in = force_in or {}
    R = rng(seed, "plan")
    plan = []
    for d in WORKDAYS:
        for ln in sorted(RATE):
            skus = LINE_SKUS[ln]
            nruns = 1 if len(skus) == 1 else R.choice([1, 2, 2])
            chosen = R.sample(skus, min(nruns, len(skus)))
            for i, sku in enumerate(chosen):
                nb = R.choice([1, 2, 2, 3]) if PRODUCTS[sku][5] <= 600 else R.choice([1, 2])
                plan.append({"day": d, "line": ln, "sku": sku, "run": "AB"[i], "n": nb})
    use = {m: {} for m in MATS}
    for r in plan:
        bkg = PRODUCTS[r["sku"]][5] * r["n"]
        for m, pct in PRODUCTS[r["sku"]][3].items():
            use[m][r["day"]] = use[m].get(r["day"], 0) + bkg * pct / 100
    RR = rng(seed, "receipts")
    receipts = []
    lot_no = {}

    def sup_lot(sup, rd):
        lot_no[sup] = lot_no.get(sup, 0) + 1
        k = lot_no[sup]
        return {"SUP-002": f"SC{rd:%y%m}{k:03d}", "SUP-003": f"FS-{rd:%y}-{k + 400:04d}",
                "SUP-007": f"MB-{88000 + k * 37 + RR.randint(0, 30)}", "SUP-011": f"MTH/{rd:%y}/{k + 100:04d}",
                "SUP-014": f"{(rd - timedelta(days=RR.randint(9, 15))):%y%m%d}-{RR.randint(1, 3)}",
                "SUP-031": f"AST-{(rd - timedelta(days=RR.randint(9, 15))):%y%m%d}-{RR.randint(1, 3)}",
                "SUP-019": f"AFD{rd:%Y%m%d}{k:02d}", "SUP-022": f"VP{rd:%y}{k:03d}", "SUP-025": f"EH{k + 2200}",
                "SUP-026": f"RMM{rd:%y%j}", "SUP-027": f"CB{k:05d}", "SUP-030": f"RGC-{rd:%m%d}-{k}"}[sup]

    def add_receipt(m, rd, kg, opening=False):
        sup = RR.choice(MAT_SUP[m])
        if sup == "SUP-014" and rd >= date(2026, 6, 15):
            sup = "SUP-031"
        rec = {"date": rd, "sup": sup, "mat": m, "slot": sup_lot(sup, rd), "kg": kg, "opening": opening}
        receipts.append(rec)
        return rec

    open_d = date(2026, 4, 28)
    for m in sorted(MATS):
        tot = sum(use[m].values())
        if tot == 0:
            continue
        per_day = tot / len(WORKDAYS)
        cyc = RR.randint(7, 11)
        add_receipt(m, open_d, max(50, round(per_day * (cyc + 4) / 25) * 25), opening=True)
        idx = 0
        while True:
            idx += cyc
            if idx >= len(WORKDAYS):
                break
            rd = WORKDAYS[max(0, idx - 3)]
            cyc = RR.randint(7, 11)
            kg = max(50, round(sum(use[m].get(x, 0) for x in WORKDAYS[idx:idx + cyc]) * 1.04 / 25) * 25 + 25)
            add_receipt(m, rd, kg)
    paps = [r for r in receipts if r["mat"] == "PAP" and not r["opening"]]
    pidx = []
    for pd in P_DATES:
        best = min(paps, key=lambda r: abs((r["date"] - pd).days))
        best["date"] = pd
        best["sup"] = "SUP-014" if pd < date(2026, 6, 15) else "SUP-031"
        best["slot"] = P_SLOT if pd < date(2026, 6, 15) else "AST-" + P_SLOT
        best["is_p"] = True
        pidx.append(paps.index(best))
    # the PAP delivery before the first P delivery is a sister lot of the same Kestrel production day
    prev = paps[pidx[0] - 1]
    prev["sup"], prev["slot"] = "SUP-014", "260514-1"
    receipts.sort(key=lambda r: (r["date"], r["mat"]))
    for i, r in enumerate(receipts):
        r["il"] = f"IL-26-{301 + i:04d}"
        r["gr"] = f"GR-{26101 + i}"
    P_ILS = [r["il"] for r in receipts if r.get("is_p")]

    queues = {m: [] for m in MATS}
    pending = list(receipts)
    pi = [0]

    def receive_until(d):
        while pi[0] < len(pending) and pending[pi[0]]["date"] <= d:
            r = pending[pi[0]]
            queues[r["mat"]].append([r["il"], r["kg"] * 1000])
            pi[0] += 1

    def draw(m, grams):
        out = []
        q = queues[m]
        while grams > 0:
            if not q:
                raise RuntimeError(f"stock-out of {m}")
            take = min(grams, q[0][1])
            out.append((q[0][0], take))
            q[0][1] -= take
            grams -= take
            if q[0][1] == 0:
                q.pop(0)
        return out

    tote_no = [10400]
    totes = {}
    batches = []
    bno = [100]
    rework = {}
    rw_no = [100]
    reserved_for = {}  # target batch id -> rw id
    for d in WORKDAYS:
        receive_until(d)
        for ln in sorted(RATE):
            runs = [r for r in plan if r["day"] == d and r["line"] == ln]
            RT = rng(seed, "line", d, ln)
            t = datetime(d.year, d.month, d.day, 6, 0) + timedelta(minutes=RT.randint(0, 25))
            pack_free = t
            for r in runs:
                sku = r["sku"]
                lot = f"{d:%y}{d.timetuple().tm_yday:03d}{ln}{r['run']}"
                for k in range(r["n"]):
                    bno[0] += 1
                    bid = f"B26-{bno[0]:04d}"
                    RB = rng(seed, "batch", bid)
                    bg = PRODUCTS[sku][5] * 1000
                    inputs = []
                    rw_in = 0
                    roll = RB.random()
                    if bid in force_in:
                        rw = reserved_for[bid]
                        amt = force_in[bid][1]
                        rework[rw]["left"] -= amt
                        rework[rw]["used"].append((bid, amt))
                        inputs.append(("REWORK", rw, amt))
                        rw_in = amt
                    else:
                        cands = sorted(rw for rw, x in rework.items() if x["sku"] in COMPAT[sku] and x["left"] > 0
                                       and not x["reserved"] and x["created"] <= d - timedelta(days=2))
                        if cands and roll < 0.35:
                            rw = cands[0]
                            amt = min(rework[rw]["left"], bg // 10 // 1000 * 1000)
                            if amt > 0:
                                rework[rw]["left"] -= amt
                                rework[rw]["used"].append((bid, amt))
                                inputs.append(("REWORK", rw, amt))
                                rw_in = amt
                    base = bg - rw_in
                    for m, pct in sorted(PRODUCTS[sku][3].items(), key=lambda x: (-x[1], x[0])):
                        need = base * pct // 100
                        if m in MAJOR:
                            while need > 0:
                                amt = min(50000, need)
                                tote_no[0] += 1
                                tid = f"T-{tote_no[0]}"
                                totes[tid] = {"mat": m, "t": t - timedelta(minutes=RB.randint(20, 90)),
                                              "pieces": draw(m, amt), "day": d, "batch": bid}
                                inputs.append((m, tid, amt))
                                need -= amt
                        else:
                            for il, g in draw(m, need):
                                inputs.append((m, il, g))
                    mix_start = t
                    mix_end = t + timedelta(minutes=RB.randint(45, 75))
                    t = mix_end + timedelta(minutes=RB.randint(5, 15))
                    out_g = RB.randint(4, 12) * 10000 if RB.random() < 0.04 else 0
                    if bid in force_out:
                        out_g = force_out[bid][0]
                    elif any(bid == v[0] for v in force_in.values()):
                        out_g = 0
                    b = {"id": bid, "sku": sku, "line": ln, "lot": lot, "day": d, "grams": bg, "inputs": inputs,
                         "mix_start": mix_start, "mix_end": mix_end, "rw_out": []}
                    b["pack_start"] = max(mix_end + timedelta(minutes=RB.randint(8, 20)), pack_free)
                    packed = bg - out_g
                    b["pack_end"] = b["pack_start"] + timedelta(hours=packed / 1000 / RATE[ln], minutes=RB.randint(3, 9))
                    pack_free = b["pack_end"] + timedelta(minutes=RB.randint(4, 12))
                    b["cases"] = packed // PRODUCTS[sku][1] // PRODUCTS[sku][2]
                    if out_g:
                        rw_no[0] += 1
                        rid = f"RW-{rw_no[0]:04d}"
                        rework[rid] = {"id": rid, "src": bid, "lot": lot, "sku": sku, "g": out_g, "left": out_g,
                                       "created": d, "used": [], "reserved": bid in force_out,
                                       "reason": RB.choice(["colour off-spec", "salt high", "particle size",
                                                            "label change-over", "moisture high"])}
                        if bid in force_out:
                            for tgt in force_out[bid][1]:
                                reserved_for[tgt] = rid
                        b["rw_out"].append((rid, out_g))
                    batches.append(b)
    return {"plan": plan, "receipts": receipts, "P_ILS": P_ILS, "totes": totes, "batches": batches,
            "rework": rework, "bid": {b["id"]: b for b in batches}}


def ils_of(S, m, src):
    if src.startswith("T-"):
        return [il for il, g in S["totes"][src]["pieces"]]
    if src.startswith("IL-"):
        return [src]
    return []


def uses(S, b, ils):
    return any(set(ils_of(S, m, s)) & set(ils) for m, s, g in b["inputs"] if m != "REWORK")


def try_seed(seed):
    try:
        S0 = simulate(seed)
    except RuntimeError:
        return None
    P1, P2 = S0["P_ILS"]
    w1 = [b for b in S0["batches"] if uses(S0, b, [P1])]
    X = next((b for b in w1 if b["sku"] == "HP-CHL-250"), None)
    if X is None:
        return None
    Y1 = next((b for b in S0["batches"] if b["sku"] == "HP-TAC-040" and 5 <= (b["day"] - X["day"]).days <= 16), None)
    Y2 = next((b for b in S0["batches"][::-1] if b["sku"] == "HP-CHL-250" and 3 <= (b["day"] - X["day"]).days <= 20), None)
    if Y1 is None or Y2 is None:
        return None
    W = next((b for b in S0["batches"] if b["sku"] == "HP-TAC-040" and (b["day"] - Y1["day"]).days >= 24
              and b["day"] >= date(2026, 7, 6) and b["day"] <= date(2026, 8, 7)), None)
    if W is None:
        return None
    W2 = next((b for b in S0["batches"] if b["sku"] == "HP-TAC-040" and (b["day"] - W["day"]).days >= 10
               and b["day"] >= date(2026, 8, 17)), None)
    if W2 is None:
        return None
    fo = {X["id"]: (120000, [Y1["id"], Y2["id"]]), Y1["id"]: (80000, [W["id"]]), W["id"]: (60000, [W2["id"]])}
    fi = {Y1["id"]: (X["id"], 60000), Y2["id"]: (X["id"], 60000), W["id"]: (Y1["id"], 80000),
          W2["id"]: (W["id"], 60000)}
    try:
        S = simulate(seed, fo, fi)
    except RuntimeError:
        return None
    S["chain"] = (X["id"], Y1["id"], Y2["id"], W["id"], W2["id"])
    return S


# ----------------------------------------------------------------------------------------------------------------
# Customers, shipping, distributors
# ----------------------------------------------------------------------------------------------------------------
RETAIL_SKUS = ["HP-SPR-250", "HP-BBQ-500", "HP-CAJ-100", "HP-TAC-040", "HP-CHL-250", "HP-GAR-150", "HP-ITL-100",
               "HP-CUR-250", "HP-STK-250", "HP-PIZ-080"]
FS_SKUS = ["HP-SAL-1KG", "HP-MEX-1KG", "HP-CAJ-100", "HP-GAR-150", "HP-ITL-100"]
CUSTOMERS = [  # id, name, ship-to name, type, order interval days, skus
    ("C-1101", "Greenway Supermarkets", "Greenway Supermarkets DC North", "retail DC", 7, RETAIL_SKUS),
    ("C-1102", "Greenway Supermarkets", "Greenway Supermarkets DC South", "retail DC", 7, RETAIL_SKUS),
    ("C-1150", "Hollins Foodstores", "Hollins Foodstores DC", "retail DC", 10, RETAIL_SKUS[:7]),
    ("C-1180", "Pennant Discount", "Pennant Discount DC", "retail DC", 14, ["HP-SPR-250", "HP-BBQ-500", "HP-TAC-040", "HP-CHL-250", "HP-GAR-150"]),
    ("C-1210", "Marlow & Co Grocers", "Marlow & Co Grocers DC", "retail DC", 10, RETAIL_SKUS[2:]),
    ("C-1230", "Fairfield Co-operative", "Fairfield Co-operative DC", "retail DC", 12, ["HP-CAJ-100", "HP-ITL-100", "HP-PIZ-080", "HP-CUR-250", "HP-GAR-150"]),
    ("C-1240", "QuickPick Convenience", "QuickPick Convenience DC", "retail DC", 21, ["HP-SPR-250", "HP-PIZ-080", "HP-ITL-100"]),
    ("C-2001", "Coastline Foodservice", "Coastline Foodservice DC1", "distributor", 7, RETAIL_SKUS + ["HP-MEX-1KG", "HP-SAL-1KG"]),
    ("C-2002", "Coastline Foodservice", "Coastline Foodservice DC2", "distributor", 9, RETAIL_SKUS),
    ("C-3010", "Prairie Grocers Co-op", "Prairie Grocers Co-op Central", "distributor", 8, RETAIL_SKUS),
    ("C-4100", "Mesa Distribution", "Mesa Distribution Warehouse", "distributor", 11, RETAIL_SKUS + ["HP-MEX-1KG", "HP-SAL-1KG"]),
    ("C-5011", "Kettle & Crumb Restaurants", "Kettle & Crumb Central Kitchen", "foodservice", 14, FS_SKUS),
    ("C-5020", "Brightside Catering", "Brightside Catering", "foodservice", 10, FS_SKUS),
    ("C-5033", "Harbour Kitchen Group", "Harbour Kitchen Group", "foodservice", 12, ["HP-SAL-1KG", "HP-MEX-1KG", "HP-CHL-250"]),
    ("C-5040", "Ridgeway Schools Catering", "Ridgeway Schools Catering", "foodservice", 14, ["HP-SAL-1KG", "HP-ITL-100", "HP-TAC-040"]),
    ("C-5052", "Northgate Hospital Supplies", "Northgate Hospital Supplies", "foodservice", 14, ["HP-SAL-1KG", "HP-ITL-100"]),
    ("C-5061", "Tollbridge Pub Co", "Tollbridge Pub Co", "foodservice", 18, ["HP-SAL-1KG", "HP-GAR-150", "HP-STK-250"]),
    ("C-5077", "Lantern Street Food Ltd", "Lantern Street Food Ltd", "foodservice", 24, ["HP-MEX-1KG", "HP-SAL-1KG"]),
]
CUST = {c[0]: c for c in CUSTOMERS}
DIST = {"C-2001": "coastline", "C-2002": "coastline", "C-3010": "prairie", "C-4100": "mesa"}


def ship(S, seed, affected_lots):
    R = rng(seed, "ship")
    stock = {}  # lot -> [sku, cases, available_from]
    for b in S["batches"]:
        st = stock.setdefault(b["lot"], [b["sku"], 0, b["day"] + timedelta(days=1)])
        st[1] += b["cases"]
    produced = {lot: v[1] for lot, v in stock.items()}
    weekly = {}
    for b in S["batches"]:
        weekly[b["sku"]] = weekly.get(b["sku"], 0) + b["cases"]
    nweeks = len(WORKDAYS) / 5
    carriers = {s: [c for c in CUSTOMERS if s in c[5]] for s in PRODUCTS}
    weight = {}
    for c in CUSTOMERS:
        for s in c[5]:
            base = {"distributor": 3.0, "retail DC": 2.0, "foodservice": 0.8}[c[3]]
            if c[0] == "C-3010":
                base = 1.6
            weight[(c[0], s)] = base * (0.7 + R.random() * 0.6)
    holds = S["holds"]
    shipments = []
    shp_no = [0]
    nxt = {c[0]: START + timedelta(days=R.randint(2, c[4])) for c in CUSTOMERS}
    done_cancel = {"C-5077": False}
    done_replace = {"C-1240": False}
    for d in days(START, SHIP_END):
        if d.weekday() >= 5:
            continue
        for c in CUSTOMERS:
            cid = c[0]
            if nxt[cid] > d:
                continue
            nxt[cid] = d + timedelta(days=c[4] + R.randint(-1, 2))
            lines = []
            for s in c[5]:
                tw = sum(weight[(x[0], s)] for x in carriers[s])
                q = round(weekly[s] / nweeks * 0.86 * weight[(cid, s)] / tw * c[4] / 7 * (0.8 + R.random() * 0.4))
                q = max(1, q)
                avail = sorted((lot for lot, v in stock.items() if v[0] == s and v[1] > 0 and v[2] <= d
                                and not (lot in holds and holds[lot] <= d)), key=lambda x: (stock[x][2], x))
                for lot in avail:
                    if q <= 0:
                        break
                    take = min(q, stock[lot][1])
                    lines.append([s, lot, take])
                    q -= take
            if not lines:
                continue
            for s_, lot, take in lines:
                stock[lot][1] -= take
            shp_no[0] += 1
            sid = f"SH{d:%y%m%d}-{shp_no[0]:04d}"
            shp = {"id": sid, "cust": cid, "date": d, "lines": [list(x) for x in lines], "status": "shipped",
                   "orig": [list(x) for x in lines], "po": f"PO{R.randint(10000, 99999)}"}
            has_aff = any(lot in affected_lots for _, lot, _ in lines)
            if cid in done_cancel and has_aff and not done_cancel[cid]:
                done_cancel[cid] = True
                shp["status"] = "cancelled"
            elif cid in done_replace and has_aff and not done_replace[cid]:
                done_replace[cid] = True
                new = []
                for s_, lot, take in lines:
                    if lot in affected_lots:
                        stock[lot][1] += take
                        alt = sorted((l2 for l2, v in stock.items() if v[0] == s_ and v[1] > 0 and v[2] <= d
                                      and l2 not in affected_lots), key=lambda x: (stock[x][2], x))
                        q = take
                        for l2 in alt:
                            if q <= 0:
                                break
                            t2 = min(q, stock[l2][1])
                            stock[l2][1] -= t2
                            new.append([s_, l2, t2])
                            q -= t2
                    else:
                        new.append([s_, lot, take])
                shp["lines"] = new
                shp["status"] = "replaced"
            elif R.random() < 0.015:
                shp["status"] = "cancelled"
            elif R.random() < 0.025 and len(lines) > 1:
                new = [list(x) for x in lines]
                i = R.randrange(len(new))
                cut = R.randint(1, max(1, new[i][2] // 2))
                new[i][2] -= cut
                stock[new[i][1]][1] += cut
                shp["lines"] = [x for x in new if x[2] > 0]
                shp["status"] = "replaced"
            if shp["status"] == "cancelled":
                for s_, lot, take in shp["lines"]:
                    stock[lot][1] += take
            shipments.append(shp)
    return shipments, stock, produced, done_cancel, done_replace


# ----------------------------------------------------------------------------------------------------------------
# Choose the seed: the story's shape must hold
# ----------------------------------------------------------------------------------------------------------------
def closure_slots(S, bid, slot_of, seen=None):
    seen = set() if seen is None else seen
    if bid in seen:
        return set()
    seen.add(bid)
    out = set()
    for m, src, g in S["bid"][bid]["inputs"]:
        if m == "REWORK":
            out |= closure_slots(S, S["rework"][src]["src"], slot_of, seen)
        else:
            for il in ils_of(S, m, src):
                out.add(slot_of[il])
    return out


def norm(s):
    return s[4:] if s.startswith("AST-") else s


def analyse(S, seed):
    P1, P2 = S["P_ILS"]
    direct = {b["id"] for b in S["batches"] if uses(S, b, S["P_ILS"])}
    aff = set(direct)
    changed = True
    while changed:
        changed = False
        for b in S["batches"]:
            if b["id"] in aff:
                continue
            for m, src, g in b["inputs"]:
                if m == "REWORK" and S["rework"][src]["src"] in aff:
                    aff.add(b["id"])
                    changed = True
    S["direct"], S["affected"] = direct, aff
    S["aff_lots"] = sorted({S["bid"][x]["lot"] for x in aff})
    X, Y1, Y2, W, W2 = S["chain"]
    bid = S["bid"]
    spr1 = [b for b in S["batches"] if b["sku"] == "HP-SPR-250" and uses(S, b, [P1])]
    bbq2 = [b for b in S["batches"] if b["sku"] == "HP-BBQ-500" and uses(S, b, [P2])]
    spr2 = [b for b in S["batches"] if b["sku"] == "HP-SPR-250" and b["line"] == "L2" and uses(S, b, [P2])
            and b["day"] >= SPEC_V4]
    spr2_lots = sorted({b["lot"] for b in spr2}, key=lambda l: next(b["day"] for b in spr2 if b["lot"] == l))
    if not (spr1 and bbq2 and len(spr2_lots) >= 2) or W not in aff or W2 not in aff:
        return False
    if uses(S, bid[W], S["P_ILS"]) or uses(S, bid[Y1], S["P_ILS"]):
        return False
    S["pos"] = [spr1[0]["lot"], bbq2[len(bbq2) // 2]["lot"], bid[W]["lot"]]
    retail = [b for b in spr2 if b["lot"] == spr2_lots[-1]][0]
    S["retail"] = retail
    # the three positive lots: their batches' supplier lots must intersect in the P lot only (after normalising)
    slot_of = {r["il"]: norm(r["slot"]) for r in S["receipts"]}
    sets = []
    for lot in S["pos"] + [retail["lot"]]:
        s = set()
        for b in S["batches"]:
            if b["lot"] == lot:
                s |= closure_slots(S, b["id"], slot_of)
        sets.append(s)
    inter = set.intersection(*sets[:3])
    if inter != {P_SLOT} or set.intersection(*sets) != {P_SLOT}:
        return False
    slot_raw = {r["il"]: r["slot"] for r in S["receipts"]}
    raw_sets = []
    for lot in S["pos"]:
        s = set()
        for b in S["batches"]:
            if b["lot"] == lot:
                s |= {x for x in closure_slots(S, b["id"], slot_raw)}
        raw_sets.append(s)
    S["raw_inter"] = sorted(set.intersection(*raw_sets))
    # retests: positives are found in late August, so holds start then
    S["holds"] = {lot: date(2026, 8, 28) + timedelta(days=i) for i, lot in enumerate(S["pos"])}
    shipments, stock, produced, dc, dr = ship(S, seed, set(S["aff_lots"]))
    if not (all(dc.values()) and all(dr.values())):
        return False
    S["shipments"], S["stock"], S["produced"] = shipments, stock, produced
    aff_lots = set(S["aff_lots"])
    final_cust = {s["cust"] for s in shipments if s["status"] != "cancelled" and any(l in aff_lots for _, l, _ in s["lines"])}
    if "C-5077" in final_cust or "C-1240" in final_cust:
        return False
    return True


SEED = None
S = None
for seed in range(7000, 7600):
    cand = try_seed(seed)
    if cand is None:
        continue
    if analyse(cand, seed):
        SEED, S = seed, cand
        break
assert S is not None, "no seed satisfies the story constraints"
R = rng(SEED, "docs")
batches, receipts, totes, rework = S["batches"], S["receipts"], S["totes"], S["rework"]
AFF = S["affected"]
AFF_LOTS = set(S["aff_lots"])
X, Y1, Y2, W, W2 = S["chain"]

# ----------------------------------------------------------------------------------------------------------------
# Distributor sales to stores
# ----------------------------------------------------------------------------------------------------------------
STORES = {"coastline": [f"S-{1000 + i}" for i in range(1, 25)] + [f"S-{2000 + i}" for i in range(1, 21)],
          "prairie": [f"PG-{4100 + i * 7:04d}" for i in range(60)],
          "mesa": [f"M{30000 + i * 13:05d}" for i in range(30)]}
TOWNS = ["Ashby", "Barnford", "Calder", "Dunmere", "Eastwick", "Falloway", "Grisham", "Hollin", "Irvale", "Jessop",
         "Kingsmere", "Larkfield", "Merrow", "Nethercott", "Oakhurst", "Pellow", "Quarry Bank", "Redlands", "Stanmore",
         "Thornby"]
STORE_NAME = {}
for k, lst in STORES.items():
    for s in lst:
        STORE_NAME[s] = {"coastline": "Coastline", "prairie": "PG Market", "mesa": "Mesa"}[k] + " " + R.choice(TOWNS)
sales = []  # dist, dc, date, store, sku, lot, units
for shp in S["shipments"]:
    if shp["status"] == "cancelled" or shp["cust"] not in DIST:
        continue
    dist = DIST[shp["cust"]]
    pool = STORES[dist]
    if dist == "coastline":
        pool = STORES[dist][:24] if shp["cust"] == "C-2001" else STORES[dist][24:]
    for sku, lot, cases in shp["lines"]:
        upc = PRODUCTS[sku][2]
        frac = 0.55 + R.random() * 0.4
        if dist == "coastline":
            left = round(cases * frac)
            while left > 0:
                q = min(left, R.randint(1, 6))
                dd = shp["date"] + timedelta(days=R.randint(2, 40))
                if dd <= CUTOFF:
                    sales.append((dist, shp["cust"], dd, R.choice(pool), sku, lot, q * upc))
                left -= q
        else:
            left = round(cases * upc * frac)
            while left > 0:
                q = min(left, R.randint(max(2, upc // 2), 3 * upc))
                dd = shp["date"] + timedelta(days=R.randint(2, 40))
                if dd <= CUTOFF:
                    sales.append((dist, shp["cust"], dd, R.choice(pool), sku, lot, q))
                left -= q
sales.sort(key=lambda x: (x[0], x[2], x[3], x[5]))

# ----------------------------------------------------------------------------------------------------------------
# Ground truth
# ----------------------------------------------------------------------------------------------------------------
bid = S["bid"]
aff_batches = sorted(AFF)
retail = S["retail"]
pack_time = retail["pack_start"] + (retail["pack_end"] - retail["pack_start"]) * 0.42
pack_time = pack_time.replace(second=0, microsecond=0)
assert retail["pack_start"] < pack_time < retail["pack_end"]
retail_bb = retail["day"] + timedelta(days=shelf_life(retail["sku"], retail["day"]))
live = [s for s in S["shipments"] if s["status"] != "cancelled"]
q7 = sorted({s["cust"] for s in live if any(l in AFF_LOTS for _, l, _ in s["lines"])})
q8 = sum(c for s in live for _, l, c in s["lines"] if l in AFF_LOTS)
q9 = sum(v[1] for lot, v in S["stock"].items() if lot in AFF_LOTS)
units_by = {}
for dist, dc, dd, store, sku, lot, units in sales:
    if lot in AFF_LOTS:
        units_by[dist] = units_by.get(dist, 0) + units
DNAME = {"coastline": "Coastline Foodservice", "prairie": "Prairie Grocers Co-op", "mesa": "Mesa Distribution"}
lot_day = {b["lot"]: (b["day"], b["sku"]) for b in batches}
q12 = min(lot_day[l][0] + timedelta(days=shelf_life(lot_day[l][1], lot_day[l][0])) for l in AFF_LOTS)
p_receipts = [r for r in receipts if r.get("is_p")]
ANSWER = {
    "q1": retail["lot"],
    "q2": sorted(S["P_ILS"]),
    "q3": sum(r["kg"] for r in p_receipts),
    "q4": len(aff_batches),
    "q5": round(sum(bid[x]["grams"] for x in aff_batches) / 1000, 3),
    "q6": len(AFF_LOTS),
    "q7": q7,
    "q8": q8,
    "q9": q9,
    "q10": DNAME[max(units_by, key=units_by.get)],
    "q11": sum(units_by.values()),
    "q12": q12.isoformat(),
}
raw_by = {}
for dist, dc, dd, store, sku, lot, units in sales:
    if lot in AFF_LOTS:
        raw = units // PRODUCTS[sku][2] if dist == "coastline" else (units if dist == "prairie" else units * PRODUCTS[sku][1] / 1000)
        raw_by[dist] = raw_by.get(dist, 0) + raw
naive_ship = [s for s in S["shipments"]]
direct_lots = {bid[x]["lot"] for x in S["direct"]}
TRAPS = {
    "seed": SEED, "chain": S["chain"], "positives": S["pos"], "retail_pack_time": str(pack_time),
    "retail_bb": retail_bb.isoformat(), "trap_q1_bb_minus_540": (retail_bb - timedelta(days=540)).isoformat(),
    "trap_q2_one_il": [S["P_ILS"][0]], "trap_raw_intersection": S["raw_inter"],
    "trap_q3_bags_plus_kg": sum(r["kg"] // 25 if r["date"] < date(2026, 7, 1) else r["kg"] for r in p_receipts),
    "trap_q4_direct_only": len(S["direct"]),
    "trap_q4_first_il_only": len([b for b in batches if uses(S, b, [S["P_ILS"][0]])]),
    "trap_q6_direct_only_lots": len(direct_lots),
    "trap_q7_with_cancelled_and_original": sorted({s["cust"] for s in S["shipments"] if any(l in AFF_LOTS for _, l, _ in s["orig"])}),
    "trap_q8_original_asn_content": sum(c for s in S["shipments"] for _, l, c in s["orig"] if l in AFF_LOTS),
    "trap_q10_raw_quantity_winner": DNAME[max(raw_by, key=raw_by.get)],
    "raw_by": {k: round(v, 3) for k, v in raw_by.items()}, "units_by": units_by,
    "trap_q12_all_540": min(lot_day[l][0] + timedelta(days=PRODUCTS[lot_day[l][1]][6]) for l in AFF_LOTS).isoformat(),
}

# ================================================================================================================
# Write the files
# ================================================================================================================
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
os.makedirs(OUT)
mat_desc = MATS


def kg3(g):
    return f"{g / 1000:.3f}"


# ---- master data
write("master/customers.csv", csv_text(["customer_id", "name", "ship_to_name", "type", "county"],
      [[c[0], c[1], c[2], c[3], R.choice(["Kent", "Essex", "Devon", "Yorkshire", "Cheshire", "Norfolk", "Somerset"])]
       for c in CUSTOMERS]))
sup_rows = []
for code, name in sorted(SUPPLIERS.items()):
    status, note = "active", ""
    if code == "SUP-014":
        status, note = "inactive from 2026-06-15", "acquired; continues as SUP-031"
    if code == "SUP-031":
        note = "formerly Kestrel Spice Co. (SUP-014)"
    sup_rows.append([code, name, status, note])
write("master/suppliers.csv", csv_text(["supplier_code", "name", "status", "note"], sup_rows))
write("master/materials.csv", csv_text(["material", "description", "handling"],
      [[m, d, "sieved into weigh-room totes" if m in MAJOR else "dispensed from the receiving lot"]
       for m, d in sorted(MATS.items())]))
xref = []
PG_ITEM = {}
MESA_ITEM = {}
for i, sku in enumerate(sorted(PRODUCTS)):
    PG_ITEM[sku] = f"{730000 + i * 17 + R.randint(0, 9)}"
    MESA_ITEM[sku] = f"HPK{R.randint(10, 99)}{i:02d}"
    xref.append([sku, "C-3010", PG_ITEM[sku], PRODUCTS[sku][0].upper()])
    xref.append([sku, "C-4100", MESA_ITEM[sku], PRODUCTS[sku][0].upper()[:24]])
write("master/item_xref.csv", csv_text(["our_sku", "customer_id", "customer_item", "customer_description"], xref))

# ---- specs
for sku, p in sorted(PRODUCTS.items()):
    def spec(version, eff, shelf, note):
        lines = [f"sku: {sku}", f"name: {p[0]}", f"version: {version}", f"effective_from: {eff}",
                 f"net_weight_g: {p[1]}", f"units_per_case: {p[2]}", f"shelf_life_days: {shelf}",
                 "best_before_rule: date of packing + shelf life; printed as BB dd/mm/yyyy with line and pack time",
                 f"lines: [{', '.join(p[4])}]", f"batch_size_kg: {p[5]}", "recipe_percent:"]
        for m, pct in sorted(p[3].items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"  {m}: {pct}")
        lines.append("rework: up to 10% of batch weight, same or compatible product (see QA-SOP-014)")
        if note:
            lines.append(f"change_note: \"{note}\"")
        return "\n".join(lines) + "\n"
    if sku == "HP-SPR-250":
        write(f"specs/{sku}_v3.yaml", spec(3, "2025-11-03", 540, "Supplier change for brown sugar."))
        write(f"specs/{sku}_v4.yaml", spec(4, SPEC_V4.isoformat(), 450, "Shelf life reduced from 540 to 450 days after "
                                           "colour stability trial ST-26-03. Applies to product packed on or after the "
                                           "effective date."))
    else:
        write(f"specs/{sku}_v{R.randint(1, 3)}.yaml", spec(R.randint(1, 3), "2025-0%d-01" % R.randint(1, 9), p[6], ""))

# ---- receiving
q2, q3, opening = [], [], []
for r in receipts:
    if r["opening"]:
        opening.append([r["il"], r["mat"], r["sup"], r["slot"], r["kg"], r["date"].isoformat()])
    elif r["date"] < date(2026, 7, 1):
        if r["mat"] in MAJOR and r["kg"] % 25 == 0:
            qty, uom = r["kg"] // 25, "BAG25"
        else:
            qty, uom = r["kg"], "KG"
        q2.append([r["gr"], r["date"].isoformat(), r["sup"], SUPPLIERS[r["sup"]], r["mat"], MATS[r["mat"]], r["slot"],
                   qty, uom, r["il"]])
    else:
        q3.append([r["gr"], r["date"], r["sup"], SUPPLIERS[r["sup"]], r["mat"], MATS[r["mat"]], r["slot"], r["kg"], r["il"]])
write("receiving/opening_stock_2026-05-01.csv", csv_text(["internal_lot", "material", "supplier_code", "supplier_lot",
                                                           "kg_on_hand", "received"], opening))
write("receiving/goods_receipts_2026Q2.csv", csv_text(["gr_no", "received", "supplier_code", "supplier_name", "material",
                                                        "material_desc", "supplier_lot", "qty", "uom", "internal_lot"], q2))
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "GR 2026 Q3"
ws.append(["Receipt", "Date received", "Vendor", "Vendor name", "Item", "Description", "Vendor batch", "Net kg",
           "Internal lot"])
for row in q3:
    ws.append(row)
save_xlsx(wb, "receiving/goods_receipts_2026Q3.xlsx")
for r in receipts:
    if r["opening"]:
        continue
    lines = [f"CERTIFICATE OF ANALYSIS", f"Supplier: {SUPPLIERS[r['sup']]}", f"Product: {MATS[r['mat']]}",
             f"Batch: {r['slot']}", f"Despatched: {(r['date'] - timedelta(days=2)):%d.%m.%Y}",
             f"Net weight: {r['kg']} kg", "", "Parameter                Result          Specification"]
    lines.append(f"Moisture                 {R.uniform(5, 11):.1f} %          max 12 %")
    if r["mat"] in ("PAP", "PAS", "CHI"):
        lines.append(f"ASTA colour              {R.randint(95, 160)}             min 90")
    lines.append(f"TPC                      {R.randint(1, 90) * 1000} cfu/g     max 1x10^6")
    lines.append("Salmonella               Absent/25 g     Absent/25 g")
    lines.append("E. coli                  <10 cfu/g       <100 cfu/g")
    lines.append("")
    lines.append("Released by QA. This certificate was generated electronically.")
    write(f"receiving/coa/{r['gr']}.txt", "\n".join(lines) + "\n")

# ---- weigh room logs
by_day = {}
for tid, tt in totes.items():
    by_day.setdefault(tt["day"], []).append((tt["t"], tid, tt))
for d in sorted(by_day):
    out = [f"#WRL 1.2 weigh room log - Fernhill - {d:%d/%m/%Y}", "#TOTE <id> <material> <filled hh:mm>",
           "#  SRC <internal lot> <kg>", ""]
    for t, tid, tt in sorted(by_day[d], key=lambda x: (x[0], x[1])):
        out.append(f"TOTE {tid} {tt['mat']} {t:%H:%M}")
        for il, g in tt["pieces"]:
            out.append(f"  SRC {il} {g / 1000:.2f}")
    write(f"weighroom/WR_{d:%Y%m%d}.log", "\n".join(out) + "\n")

# ---- MES batch records
for b in batches:
    if b["day"] < MES_V2:
        rec = {"batch": b["id"], "product": b["sku"], "line": b["line"], "lot": b["lot"],
               "mix_start": b["mix_start"].strftime("%Y-%m-%dT%H:%M"), "mix_end": b["mix_end"].strftime("%Y-%m-%dT%H:%M"),
               "pack_start": b["pack_start"].strftime("%Y-%m-%dT%H:%M"), "pack_end": b["pack_end"].strftime("%Y-%m-%dT%H:%M"),
               "batch_kg": b["grams"] / 1000,
               "inputs": [{"mat": m, "src": src, "kg": round(g / 1000, 3)} for m, src, g in b["inputs"]],
               "rework_out": [{"rw": rid, "kg": g / 1000} for rid, g in b["rw_out"]],
               "cases_packed": b["cases"], "operator": R.choice(["JH", "PK", "SM", "AR", "TL", "BW"])}
    else:
        rec = {"schema": "mes2", "batchId": b["id"], "sku": b["sku"], "lineId": b["line"], "lotCode": b["lot"],
               "times": {"mixStart": b["mix_start"].strftime("%Y-%m-%d %H:%M:%S"),
                         "mixEnd": b["mix_end"].strftime("%Y-%m-%d %H:%M:%S"),
                         "packStart": b["pack_start"].strftime("%Y-%m-%d %H:%M:%S"),
                         "packEnd": b["pack_end"].strftime("%Y-%m-%d %H:%M:%S")},
               "sizeG": b["grams"],
               "consumption": [{"material": "RWK" if m == "REWORK" else m, "container": src, "qtyG": g}
                               for m, src, g in b["inputs"]],
               "outputs": {"cases": b["cases"], "rework": [{"id": rid, "qtyG": g} for rid, g in b["rw_out"]]},
               "signedBy": R.choice(["jhale", "pkaur", "smorris", "arees", "tlowe", "bwade"])}
    write(f"mes/batches/{b['day']:%Y-%m}/{b['id']}.json", json.dumps(rec, indent=1))

# ---- rework register
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Rework 2026"
ws.append(["RW No", "Created", "Source batch", "Source lot", "Source SKU", "Qty kg", "Reason", "Used in", "Status"])
for rid in sorted(rework):
    x = rework[rid]
    used = "; ".join(f"{u} ({g / 1000:.0f} kg)" for u, g in x["used"])
    status = "Closed" if x["left"] == 0 else ("Open" if x["used"] or x["created"] > date(2026, 8, 14) else "Scrapped")
    ws.append([rid, x["created"], x["src"], x["lot"], x["sku"], x["g"] / 1000, x["reason"], used, status])
save_xlsx(wb, "qa/rework_register_2026.xlsx")

# ---- LIMS
lims = []
for r in receipts:
    if r["opening"]:
        continue
    d = r["date"]
    lims.append((d, "RM", r["il"], "Moisture", f"{R.uniform(5, 11):.1f}", "%"))
    if r["mat"] in ("PAP", "PAS", "CHI", "CUM", "PEP", "GAR", "ONI", "ORE", "BAS", "THY", "COR", "TUR", "FEN", "PAR"):
        lims.append((d + timedelta(days=1), "RM", r["il"], "Salmonella /25g", "Not detected", ""))
        lims.append((d + timedelta(days=1), "RM", r["il"], "TPC", f"{R.randint(2, 95)}000", "cfu/g"))
lots_all = sorted({b["lot"] for b in batches})
lot_first = {}
for b in batches:
    lot_first.setdefault(b["lot"], b)
for lot in lots_all:
    if R.random() < 0.16:
        d = lot_first[lot]["day"] + timedelta(days=1)
        lims.append((d, "FG", lot, "Salmonella /25g", "Not detected", ""))
        lims.append((d, "FG", lot, "TPC", f"{R.randint(1, 60)}000", "cfu/g"))
SWABS = ["L1 mixer lid", "L2 filler hopper", "L3 drain", "L4 sieve outlet", "Weigh room floor", "Rework store"]
for d in WORKDAYS:
    if d.weekday() == 2:
        for sw in SWABS:
            res = "Not detected"
            if sw == "L3 drain" and d == date(2026, 8, 19):
                res = "DETECTED"
            lims.append((d, "ENV", sw, "Salmonella", res, ""))
            lims.append((d, "ENV", sw, "Listeria spp.", "Not detected", ""))
for sw in ("L3 drain", "L3 drain", "L3 filler"):
    lims.append((date(2026, 8, 21), "ENV", sw, "Salmonella", "Not detected", ""))
retest = [l for l in lots_all if lot_first[l]["sku"] in ("HP-SPR-250", "HP-BBQ-500", "HP-CHL-250", "HP-STK-250",
                                                          "HP-TAC-040", "HP-MEX-1KG") and lot_first[l]["day"] >= date(2026, 6, 1)]
retest = sorted(R.sample(retest, 34) + S["pos"])
retest = sorted(set(retest))
retest = [l for l in retest if l != S["retail"]["lot"]]
for i, lot in enumerate(retest):
    d = date(2026, 8, 26) + timedelta(days=i % 9)
    lims.append((d, "RETAINED", lot, "Salmonella /25g", "DETECTED" if lot in S["pos"] else "Not detected", ""))
lims.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
by_month = {}
for i, row in enumerate(lims):
    by_month.setdefault(row[0].strftime("%Y-%m"), []).append((f"S26-{4100 + i:06d}",) + row)
for mth in sorted(by_month):
    out = [f"LIMS EXPORT {mth}  Halloran & Pike Fernhill QC laboratory", "",
           f"{'SAMPLE_NO':<12}{'SAMPLED':<12}{'KIND':<10}{'REFERENCE':<20}{'TEST':<18}{'RESULT':<14}{'UNIT':<6}"]
    for sn, d, kind, ref, test, res, unit in by_month[mth]:
        out.append(f"{sn:<12}{d:%d/%m/%Y}  {kind:<10}{ref:<20}{test:<18}{res:<14}{unit:<6}".rstrip())
    write(f"qa/lims/LIMS_{mth}.txt", "\n".join(out) + "\n")

# ---- EDI ASNs
ctrl = [4100]
asn_files = []


def asn_text(shp, purpose, when, body_from=None):
    ctrl[0] += R.randint(1, 3)
    c = ctrl[0]
    cid = shp["cust"]
    if body_from is not None:
        pc, ptxt = body_from
        txt = ptxt.replace(f"*{pc:09d}*", f"*{c:09d}*").replace(f"*{pc}*X*", f"*{c}*X*")
        txt = txt.replace(f"GE*1*{pc}~", f"GE*1*{c}~").replace(f"IEA*1*{pc:09d}~", f"IEA*1*{c:09d}~")
        txt = re.sub(r"(ISA\*.*?\*)(\d{6})\*(\d{4})\*", lambda m: f"{m.group(1)}{when:%y%m%d}*{when:%H%M}*", txt, count=1)
        txt = re.sub(r"GS\*SH\*HALLORANPIKE\*(\S+?)\*\d{8}\*\d{4}\*", lambda m: f"GS*SH*HALLORANPIKE*{m.group(1)}*{when:%Y%m%d}*{when:%H%M}*", txt, count=1)
        return c, txt
    segs = [f"ISA*00*          *00*          *ZZ*HALLORANPIKE   *ZZ*{cid:<15}*{when:%y%m%d}*{when:%H%M}*U*00401*{c:09d}*0*P*>",
            f"GS*SH*HALLORANPIKE*{cid}*{when:%Y%m%d}*{when:%H%M}*{c}*X*004010", "ST*856*0001",
            f"BSN*{purpose}*{shp['id']}*{shp['date']:%Y%m%d}*{when:%H%M}", f"DTM*011*{shp['date']:%Y%m%d}"]
    if purpose == "01":
        segs += ["HL*1**S", f"N1*ST*{CUST[cid][2].upper()}*92*{cid}", "CTT*0"]
    else:
        segs += ["HL*1**S", "TD5**2*" + R.choice(["FRTL", "PALX", "HNSW"]), "N1*SF*HALLORAN AND PIKE SEASONINGS*92*HP01",
                 f"N1*ST*{CUST[cid][2].upper()}*92*{cid}", "HL*2*1*O", f"PRF*{shp['po']}"]
        hl = 2
        n_items = 0
        lines = list(shp["lines"])
        pal = []
        while lines:
            k = R.randint(1, 4)
            pal.append(lines[:k])
            lines = lines[k:]
        for pl in pal:
            hl += 1
            ph = hl
            segs += [f"HL*{ph}*2*T", f"MAN*GM*0050{R.randint(10 ** 13, 10 ** 14 - 1)}"]
            for sku, lot, cases in pl:
                hl += 1
                n_items += 1
                segs += [f"HL*{hl}*{ph}*I", f"LIN**VN*{sku}*LT*{lot}", f"SN1**{cases}*CA"]
        segs.append(f"CTT*{n_items}")
    segs.append(f"SE*{len(segs) - 1}*0001")
    segs += [f"GE*1*{c}", f"IEA*1*{c:09d}"]
    return c, "~\n".join(segs) + "~\n"


for shp in S["shipments"]:
    t0 = datetime(shp["date"].year, shp["date"].month, shp["date"].day, R.randint(9, 16), R.randint(0, 59))
    first = dict(shp)
    first["lines"] = shp["orig"]
    c, txt = asn_text(first, "00", t0)
    asn_files.append((t0, c, txt))
    if R.random() < 0.05:
        t2 = t0 + timedelta(minutes=R.randint(20, 300))
        c2, txt2 = asn_text(first, "00", t2, body_from=(c, txt))
        asn_files.append((t2, c2, txt2))
    if shp["status"] == "cancelled":
        tc = t0 + timedelta(hours=R.randint(2, 20))
        c, txt = asn_text(shp, "01", tc)
        asn_files.append((tc, c, txt))
    elif shp["status"] == "replaced":
        tr = t0 + timedelta(hours=R.randint(1, 6))
        c, txt = asn_text(shp, "05", tr)
        asn_files.append((tr, c, txt))
for t, c, txt in asn_files:
    write(f"edi/outbound/{t:%Y%m}/ASN_{c:09d}.edi", txt)

# ---- WMS snapshot
inv = []
for lot in sorted(S["stock"]):
    sku, cases, _ = S["stock"][lot]
    if cases <= 0:
        continue
    status = "QA HOLD" if lot in S["holds"] else "AVAILABLE"
    if cases > 20 and R.random() < 0.4:
        a = R.randint(1, cases - 1)
        parts = [(f"PF-{R.randint(1, 40):02d}", a), (f"R{R.randint(1, 9)}-{R.randint(1, 30):02d}-{R.randint(1, 4)}", cases - a)]
    else:
        parts = [(f"R{R.randint(1, 9)}-{R.randint(1, 30):02d}-{R.randint(1, 4)}", cases)]
    if status == "QA HOLD":
        parts = [("QH-01", cases)]
    for loc, n in parts:
        inv.append([loc, sku, lot, n, status])
inv.sort(key=lambda x: (x[1], x[2], x[0]))
write("wms/inventory_snapshot_2026-09-14_0600.csv", csv_text(["location", "sku", "lot", "cases", "status"], inv))

# ---- distributor reports
co = {}
for dist, dc, dd, store, sku, lot, units in sales:
    if dist == "coastline":
        we = dd + timedelta(days=(6 - dd.weekday()))
        co.setdefault(we, []).append(["DC1" if dc == "C-2001" else "DC2", we.isoformat(), store, STORE_NAME[store], sku,
                                      lot, units // PRODUCTS[sku][2]])
for we in sorted(co):
    write(f"distributors/coastline/coastline_store_deliveries_{we:%Y%m%d}.csv",
          csv_text(["dc", "week_ending", "store_id", "store_name", "supplier_item", "lot", "cases"], co[we]))
pg = {}
for dist, dc, dd, store, sku, lot, units in sales:
    if dist == "prairie":
        pg.setdefault(dd.strftime("%Y-%m"), []).append([dd, store, STORE_NAME[store], PG_ITEM[sku],
                                                        PRODUCTS[sku][0].upper(), lot, units, "EA"])
for mth in sorted(pg):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Outbound"
    ws.append([f"Prairie Grocers Co-op - outbound to stores - supplier HALLORAN & PIKE - {mth}"])
    ws.append([])
    ws.append(["Ship Date", "Store No", "Store", "PG Item", "Description", "Lot/Batch", "Qty", "UOM"])
    for row in pg[mth]:
        ws.append(row)
    save_xlsx(wb, f"distributors/prairie/PGC_outbound_{mth}.xlsx")
me = {}
for dist, dc, dd, store, sku, lot, units in sales:
    if dist == "mesa":
        wk = dd - timedelta(days=dd.weekday())
        lt = f"{lot[:5]}-{lot[5:7]}-{lot[7]}"
        me.setdefault(wk, []).append(f"{dd:%Y%m%d}{store:<8}{MESA_ITEM[sku]:<10}{lt:<12}{units * PRODUCTS[sku][1] / 1000:>10.3f}")
for wk in sorted(me):
    hdr = [f"MESA DISTRIBUTION  OUTBOUND BY SUPPLIER  HALLORAN+PIKE  WEEK OF {wk:%d%m%Y}",
           f"{'DATE':<8}{'STORE':<8}{'ITEM':<10}{'LOT':<12}{'NET KG':>10}", "-" * 48]
    write(f"distributors/mesa/MESA_OUT_{wk:%Y%m%d}.txt", "\n".join(hdr + me[wk]) + "\n")

# ---- complaints
CATS = ["lumps in product", "foreign body (plastic)", "tastes too salty", "seal broken", "wrong label",
        "product faded", "insect in pack", "too spicy", "sachet empty", "allergic reaction (suspected)", "illness after eating"]
for i in range(72):
    sku = R.choice(sorted(PRODUCTS))
    d = date(2026, 6, 1) + timedelta(days=R.randint(0, 100))
    lot = R.choice([l for l in lots_all if l.startswith(f"{min(d, END):%y}")] or lots_all)
    b = lot_first[lot]
    bb = b["day"] + timedelta(days=shelf_life(b["sku"], b["day"]))
    pt = b["pack_start"] + (b["pack_end"] - b["pack_start"]) * R.random()
    txt = [f"Complaint: CMP-26{301 + i:03d}", f"Received: {d:%d/%m/%Y}", f"Channel: {R.choice(['phone', 'web form', 'email'])}",
           f"Product: {PRODUCTS[b['sku']][0]}", f"Pack code: BB {bb:%d/%m/%Y} {b['line']} {pt:%H:%M}",
           f"Category: {R.choice(CATS)}", "",
           R.choice(["Customer says the product was hard and lumpy when opened.",
                     "Customer found what looks like a piece of blue plastic.",
                     "Customer reports stomach upset the day after a barbecue; no sample available.",
                     "Customer unhappy with colour, says it looks pale.",
                     "Customer says the sachet was half empty."]),
           "", f"Outcome: {R.choice(['voucher sent', 'replacement sent', 'no further action', 'sample requested'])}"]
    write(f"complaints/CMP-26{301 + i:03d}.txt", "\n".join(txt) + "\n")

# ---- mail
mails = []


def mail(dt, frm, to, subj, body):
    mails.append((dt, frm, to, subj, body))


gar_decoy = next(r for r in receipts if r["mat"] == "GAR" and r["sup"] == "SUP-007" and not r["opening"])
p2 = [r for r in receipts if r.get("is_p")][1]
mail(datetime(2026, 6, 12, 10, 4), "accounts@kestrelspice.example", "purchasing@halloranpike.example",
     "Kestrel Spice Co. is now Ardent Spice Traders",
     "Dear customer,\n\nFollowing the acquisition of Kestrel Spice Co. by Ardent Spice Traders Ltd, all orders from 15 June "
     "2026 will be invoiced and delivered by Ardent Spice Traders. Please update your supplier records.\n\nProducts, "
     "specifications and production sites do not change. On labels and certificates our batch numbers now carry the "
     "prefix AST-; the number that follows is the same production batch number as before.\n\nKind regards\nAccounts team")
mail(datetime(2026, 6, 15, 9, 30), "purchasing@halloranpike.example", "qa@halloranpike.example",
     "FW: Kestrel Spice Co. is now Ardent Spice Traders", "FYI - new supplier code SUP-031 set up in the system, SUP-014 "
     "closed. Open order PO-55120 (smoked paprika, remaining quantity of their May batch) will be delivered by Ardent.")
mail(datetime(2026, 7, 14, 16, 2), "it@halloranpike.example", "all-production@halloranpike.example",
     "MES upgrade on Monday 20 July", "Hi all,\n\nThe MES moves to version 2 on Monday 20 July. Batch records will look "
     "different in the export (new field names, weights in grams). Old records stay as they are.\n\nIT")
mail(datetime(2026, 6, 3, 8, 41), "qa@halloranpike.example", "all-production@halloranpike.example", "Reminder: rework",
     "Rework must be logged in the rework register and booked in MES against the batch that uses it. Max 10%, same or "
     "compatible product only (QA-SOP-014 appendix B).")
mail(datetime(2026, 8, 20, 11, 15), "qa@halloranpike.example", "ops@halloranpike.example", "L3 drain swab positive",
     "Weekly swab of the L3 drain on 19/08 came back positive for Salmonella. The drain is outside the product zone. "
     "Deep clean done last night, three follow-up swabs taken 21/08.")
mail(datetime(2026, 8, 24, 15, 37), "food.safety@ashby-council.example", "qa@halloranpike.example",
     "Retail sample result - Salmonella - Smoky Paprika Rub",
     f"Dear Sir or Madam,\n\nAs part of our routine sampling programme we purchased a jar of Halloran & Pike Smoky "
     f"Paprika Rub 250 g from a retail store in Ashby on 11/08/2026. Salmonella spp. was detected in the sample "
     f"(serotype to follow).\n\nThe pack is marked: BB {retail_bb:%d/%m/%Y} {retail['line']} {pack_time:%H:%M}\n\n"
     f"Please let us know which batch this is and what action you are taking.\n\nEnvironmental Health, Ashby Council")
mail(datetime(2026, 8, 25, 9, 12), "qa@halloranpike.example", "ops@halloranpike.example", "RE: Retail sample result",
     f"Working back from the BB date with the 540-day shelf life gives a packing date of "
     f"{retail_bb - timedelta(days=540):%d/%m/%Y}, which is before anything we have in MES for this year. Could be a "
     f"printer date error. I have asked the council for a photo of the pack.")
mail(datetime(2026, 8, 26, 8, 3), "qa@halloranpike.example", "lab@halloranpike.example", "Retained sample retests",
     "Please retest retained samples of paprika-containing lots from June to August for Salmonella, priority SPR, BBQ, "
     "CHL and STK, plus a few TAC and MEX. List attached in LIMS as RETAINED.")
mail(datetime(2026, 9, 2, 13, 44), "quality@morrowbotanicals.example", "qa@halloranpike.example",
     "Precautionary notice: garlic powder", f"Dear customer,\n\nWe have been informed that batch {gar_decoy['slot']} of "
     f"garlic powder may contain traces of peanut that are not declared. No microbiological issue is involved. If you "
     f"hold stock of this batch, please quarantine it.\n\nMorrow Botanicals Quality")
mail(datetime(2026, 9, 4, 17, 20), "lab@halloranpike.example", "qa@halloranpike.example", "Retest results",
     "Retests done. Positives entered in LIMS (DETECTED). Everything else not detected so far.")
mail(datetime(2026, 9, 9, 10, 0), "qa@halloranpike.example", "md@halloranpike.example", "Recall scope",
     "We need the full scope before we call the FSA: source lot, every batch and finished lot that contains it, who "
     "got what, what is still in our warehouse and what the distributors sold on to stores.")
NOISE = [("haulage@redline-freight.example", "Collection times next week", "Collections move to 14:00 next week."),
         ("maintenance@halloranpike.example", "L4 sieve screen replaced", "Screen replaced on L4, no product impact."),
         ("hr@halloranpike.example", "Summer rota", "Please confirm your summer leave by Friday."),
         ("orders@greenway.example", "Forecast update", "Please see attached forecast for the next 8 weeks."),
         ("planning@halloranpike.example", "Next week's plan", "Plan attached; L3 runs TAC Monday to Wednesday."),
         ("sales@halloranpike.example", "Promotion BBQ rub", "Greenway runs a BBQ promotion in July, expect higher orders."),
         ("purchasing@halloranpike.example", "Sugar price increase", "Fenland raises prices by 4% from August.")]
for i in range(52):
    frm, subj, body = R.choice(NOISE)
    d = START + timedelta(days=R.randint(0, 125))
    mail(datetime(d.year, d.month, d.day, R.randint(7, 17), R.randint(0, 59)), frm, "team@halloranpike.example", subj, body)
mails.sort(key=lambda x: x[0])
for i, (dt, frm, to, subj, body) in enumerate(mails):
    txt = (f"From: {frm}\nTo: {to}\nSubject: {subj}\nDate: {dt:%a, %d %b %Y %H:%M:%S} +0100\n"
           f"Message-ID: <{dt:%Y%m%d%H%M}.{i:04d}@mail.halloranpike.example>\n\n{body}\n")
    write(f"mail/{dt:%Y%m%d}_{i:03d}.eml", txt)

write("README.txt", """Halloran & Pike Seasonings - Fernhill plant - recall investigation file, 14 September 2026
=====================================================================================

Copies of the records QA pulled together. Nothing has been cleaned up.

  master/        customers, suppliers, materials, customer item numbers
  specs/         product specifications (one file per version)
  receiving/     goods receipts, opening stock, supplier certificates
  weighroom/     weigh-room logs (sieving of bulk materials into totes)
  mes/           MES batch records, one file per batch
  qa/            LIMS exports and the rework register
  edi/           outbound EDI advance ship notices (X12 856) as sent to customers
  wms/           warehouse stock snapshot
  distributors/  store delivery reports that distributors send us
  complaints/    consumer complaints
  mail/          relevant e-mail
""")

print(json.dumps(TRAPS, default=str))
print(json.dumps(ANSWER))
