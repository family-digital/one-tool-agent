"""Reference solution for df-inventory-shortfall: reads data/ only."""
import re
from datetime import datetime

import pandas as pd
from openpyxl import load_workbook

wb = load_workbook("data/inventory_nov2026.xlsx", data_only=True)

packs = {}
ws = wb["Pack sizes"]
for row in ws.iter_rows(min_row=2, values_only=True):
    if row[0] is not None:
        packs[f"{int(row[0]):06d}"] = int(row[3])

CODE = {"North": "NTH", "South": "STH", "East": "EST"}
supply = {}
for sheet, wh in CODE.items():
    ws = wb[sheet]
    # header rows: find the row holding "SKU", the next row holds Cases/Units
    hdr = next(r for r in range(1, 15) if ws.cell(r, 1).value == "SKU")
    groups, cols = None, {}
    for c in range(3, ws.max_column + 1):
        top = ws.cell(hdr, c).value
        if top is not None:
            groups = top
        sub = ws.cell(hdr + 1, c).value
        cols[c] = (groups, sub)
    for r in range(hdr + 2, ws.max_row + 1):
        sku = ws.cell(r, 1).value
        if sku is None:
            continue
        s = str(sku).strip()
        if not re.fullmatch(r"\d+", s):
            continue  # category header rows
        code = f"{int(s):06d}"
        units = 0
        for c, (g, sub) in cols.items():
            v = ws.cell(r, c).value or 0
            units += v * packs[code] if sub == "Cases" else v
        supply[(wh, code)] = supply.get((wh, code), 0) + units

o = pd.read_csv("data/orders.csv", dtype=str)
o["revision"] = o["revision"].astype(int)
cur = o[o["revision"] == o.groupby("order_id")["revision"].transform("max")].copy()


def parse_date(s):
    s = s.strip()
    if "/" in s:
        return datetime.strptime(s, "%d/%m/%Y").date()
    return datetime.strptime(s, "%Y-%m-%d").date()


cur["ship"] = cur["ship_date"].map(parse_date)
cur = cur[(cur["status"].str.strip().str.lower() != "cancelled")
          & cur["ship"].map(lambda d: d.year == 2026 and d.month == 11)]
WH = {"nth": "NTH", "north": "NTH", "sth": "STH", "south": "STH", "est": "EST", "east": "EST"}
cur["wh"] = cur["ship_from"].str.strip().str.lower().map(WH)
assert cur["wh"].notna().all(), "unmapped warehouse code"
cur["code"] = cur["sku"].str.strip().str.upper().str.removeprefix("SKU-").map(lambda s: f"{int(s):06d}")
u = cur["uom"].str.strip().str.lower()
assert u.isin(["cs", "case", "ea", "each"]).all()
cur["units"] = cur["qty"].astype(int) * cur["code"].map(packs).where(u.isin(["cs", "case"]), 1)
dem = cur.groupby(["wh", "code"])["units"].sum().to_dict()

pos = {k: supply.get(k, 0) - dem.get(k, 0) for k in set(supply) | set(dem)}
short = sorted(((-v, f"{w}-{c}") for (w, c), v in pos.items() if v < 0), key=lambda x: (-x[0], x[1]))
print(",".join(k for _, k in short[:5]))
