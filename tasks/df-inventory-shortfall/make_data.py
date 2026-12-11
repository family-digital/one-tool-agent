"""Generate data/ for df-inventory-shortfall and print the ground-truth answer."""
import csv
import os
import random
import re
import shutil
import zipfile
from datetime import date, datetime, timedelta, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(1129)

CATS = ["Beverages", "Snacks", "Dairy", "Household", "Personal care"]
WHS = [("NTH", "North"), ("STH", "South"), ("EST", "East")]
NOUNS = {"Beverages": ["Cola", "Lemonade", "Iced tea", "Sparkling water", "Orange juice", "Cold brew"],
         "Snacks": ["Pretzels", "Crisps", "Trail mix", "Rice cakes", "Granola bar", "Popcorn"],
         "Dairy": ["Oat milk", "Yoghurt", "Cheddar", "Butter", "Kefir", "Cream"],
         "Household": ["Dish soap", "Sponges", "Bin bags", "Foil", "Detergent", "Paper towels"],
         "Personal care": ["Toothpaste", "Shampoo", "Hand soap", "Deodorant", "Lip balm", "Razors"]}


def normalize_xlsx(path):
    """Rewrite the workbook with fixed zip and document timestamps so the output is byte-identical."""
    with zipfile.ZipFile(path) as z:
        entries = [(i.filename, z.read(i.filename)) for i in z.infolist()]
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries:
            if name == "docProps/core.xml":
                data = re.sub(rb"<dcterms:modified([^>]*)>[^<]*<", rb"<dcterms:modified\1>2026-12-01T09:00:00Z<", data)
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 1, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    codes = R.sample(range(1000, 99999), 170)
    skus = []
    for c in codes:
        cat = R.choice(CATS)
        skus.append({"code": f"{c:06d}", "cat": cat, "pack": R.choice([6, 8, 12, 12, 24]),
                     "desc": f"{R.choice(NOUNS[cat])} {R.choice(['250ml', '500g', '1L', 'x4', 'family', 'mini', 'XL', 'classic'])}"})
    pack = {s["code"]: s["pack"] for s in skus}

    stock = {}  # (wh, code) -> dict of units components
    for wh, _ in WHS:
        for s in R.sample(skus, 115):
            p = s["pack"]
            row = {k: (R.randint(0, 30), R.randint(0, p - 1)) for k in ("open", "recv")}
            adj_units = R.choice([0, 0, 0, -R.randint(1, 30), R.randint(1, 10)])
            adj_cases = R.choice([0, 0, 0, 0, -R.randint(1, 3)])
            row["adj"] = (adj_cases, adj_units)
            stock[(wh, s["code"])] = row

    def supply(key):
        p = pack[key[1]]
        return sum(c * p + u for c, u in stock[key].values()) if key in stock else 0

    # ---- orders ----
    wh_variants = {"NTH": ["NTH", "NTH", "nth", "Nth ", "NORTH"], "STH": ["STH", "STH", "sth", "South", " STH"],
                   "EST": ["EST", "EST", "est", "East", "EST "]}
    orders = []  # list of revisions: dict(order, rev, status, ship, channel, lines=[(wh, code, qty, uom)])
    keys = list(stock.keys())
    oid = 70000
    for _ in range(3400):
        oid += R.randint(1, 3)
        channel = R.choice(["web", "web", "web", "edi"])
        ship = date(2026, 10, 24) + timedelta(days=R.randint(0, 43))
        nlines = R.choice([1, 1, 2, 2, 3, 4])
        lines = []
        for _ in range(nlines):
            wh, code = R.choice(keys) if R.random() < 0.97 else (R.choice(WHS)[0], R.choice(skus)["code"])
            if R.random() < 0.3:
                lines.append((wh, code, R.randint(1, 4), "CS"))
            else:
                lines.append((wh, code, R.randint(1, 30), "EA"))
        revs = [{"order": oid, "rev": 1, "status": R.choice(["open", "open", "picked"]), "ship": ship,
                 "channel": channel, "lines": lines}]
        r = R.random()
        if r < 0.30:
            nrev = 2 if r < 0.24 else 3
            for k in range(2, nrev + 1):
                prev = revs[-1]
                new_lines = list(prev["lines"])
                op = R.random()
                if op < 0.35 and len(new_lines) > 1:
                    new_lines.pop(R.randrange(len(new_lines)))
                elif op < 0.7:
                    i = R.randrange(len(new_lines))
                    wh, code, q, u = new_lines[i]
                    new_lines[i] = (wh, code, max(1, q + R.choice([-5, -2, 3, 6, 10])), u)
                else:
                    wh, code = R.choice(keys)
                    new_lines.append((wh, code, R.randint(1, 20), "EA"))
                nship = prev["ship"] + timedelta(days=R.choice([0, 0, 0, 3, 7, -4]))
                revs.append({"order": oid, "rev": k, "status": R.choice(["open", "picked"]), "ship": nship,
                             "channel": channel, "lines": new_lines})
        r = R.random()
        if r < 0.07:
            last = revs[-1]
            revs.append({**last, "rev": last["rev"] + 1, "status": "cancelled"})
        elif r < 0.09:
            last = revs[-1]
            revs.append({**last, "rev": last["rev"] + 1, "status": "cancelled"})
            revs.append({**last, "rev": last["rev"] + 2, "status": "open"})
        orders.extend(revs)

    # truth
    latest = {}
    for o in orders:
        if o["order"] not in latest or o["rev"] > latest[o["order"]]["rev"]:
            latest[o["order"]] = o

    def demand_of(revs, count_cs=True, nov=lambda d: d.year == 2026 and d.month == 11):
        dem = {}
        for o in revs:
            if o["status"] == "cancelled" or not nov(o["ship"]):
                continue
            for wh, code, q, u in o["lines"]:
                units = q * pack[code] if (u == "CS" and count_cs) else q
                dem[(wh, code)] = dem.get((wh, code), 0) + units
        return dem

    def top5(dem, sup=supply):
        allk = set(dem) | set(stock)
        pos = {k: sup(k) - dem.get(k, 0) for k in allk}
        short = sorted(((-v, f"{k[0]}-{k[1]}") for k, v in pos.items() if v < 0), key=lambda x: (-x[0], x[1]))
        return short

    dem = demand_of(latest.values())
    short = top5(dem)

    # ---- write orders.csv ----
    rows = []
    t0 = datetime(2026, 10, 10, tzinfo=timezone.utc)
    base = {}
    for o in orders:
        if o["order"] not in base:
            base[o["order"]] = t0 + timedelta(minutes=R.randint(0, 40000))
        created = base[o["order"]] + timedelta(minutes=1500 * (o["rev"] - 1) + (o["order"] * 37) % 600)
        ship = o["ship"].strftime("%d/%m/%Y") if o["channel"] == "edi" else o["ship"].isoformat()
        for wh, code, q, u in o["lines"]:
            whs = R.choice(wh_variants[wh])
            c = int(code)
            sku = R.choice([f"SKU-{code}", f"SKU-{code}", code, str(c)])
            uom = R.choice({"CS": ["CS", "cs", "case"], "EA": ["EA", "EA", "ea", "each"]}[u])
            rows.append([o["order"], o["rev"], created.strftime("%Y-%m-%dT%H:%M:%SZ"), o["channel"], ship, whs, sku, q, uom,
                         o["status"]])
    R.shuffle(rows)
    with open(os.path.join(OUT, "orders.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "revision", "revised_at", "channel", "ship_date", "ship_from", "sku", "qty", "uom", "status"])
        w.writerows(rows)

    # ---- workbook ----
    wb = Workbook()
    ws = wb.active
    ws.title = "Notes"
    notes = ["Monthly stock position workbook, November 2026.",
             "One sheet per distribution centre. Quantities are split into full cases and loose units;",
             "units per case are listed on the 'Pack sizes' sheet.",
             "Adjustments are stock-count corrections (negative = shrinkage).",
             "Prepared by inventory control. Figures as at month start; orders are not included."]
    for i, t in enumerate(notes, 1):
        ws.cell(i, 1, t)

    for wh, name in WHS:
        ws = wb.create_sheet(name)
        ws.cell(1, 1, f"Monthly stock position - {name} DC").font = Font(bold=True, size=13)
        ws.cell(2, 1, "Period: November 2026")
        swapped = wh == "EST"
        groups = [("Opening stock (1 Nov)", "open"), ("Received", "recv"), ("Adjustments", "adj")]
        ws.cell(4, 1, "SKU"); ws.merge_cells(start_row=4, start_column=1, end_row=5, end_column=1)
        ws.cell(4, 2, "Description"); ws.merge_cells(start_row=4, start_column=2, end_row=5, end_column=2)
        col = 3
        for title, _ in groups:
            ws.cell(4, col, title)
            ws.merge_cells(start_row=4, start_column=col, end_row=4, end_column=col + 1)
            sub = ["Units", "Cases"] if swapped else ["Cases", "Units"]
            ws.cell(5, col, sub[0]); ws.cell(5, col + 1, sub[1])
            for c in range(col, col + 2):
                ws.cell(4, c).alignment = Alignment(horizontal="center")
            col += 2
        for c in range(1, 9):
            ws.cell(4, c).font = Font(bold=True); ws.cell(5, c).font = Font(bold=True)
        r = 6
        items = sorted([s for s in skus if (wh, s["code"]) in stock], key=lambda s: (CATS.index(s["cat"]), s["code"]))
        grand = [0] * 6
        for cat in CATS:
            cat_items = [s for s in items if s["cat"] == cat]
            if not cat_items:
                continue
            ws.cell(r, 1, cat.upper()).font = Font(bold=True)
            r += 1
            sub_tot = [0] * 6
            for s in cat_items:
                st = stock[(wh, s["code"])]
                ws.cell(r, 1, int(s["code"]) if swapped else s["code"])
                ws.cell(r, 2, s["desc"])
                vals = []
                for _, key in groups:
                    cs, un = st[key]
                    vals += [un, cs] if swapped else [cs, un]
                for j, v in enumerate(vals):
                    if v != 0 or R.random() < 0.5:
                        ws.cell(r, 3 + j, v)
                    sub_tot[j] += v
                r += 1
            ws.cell(r, 2, f"Subtotal {cat}").font = Font(italic=True)
            for j, v in enumerate(sub_tot):
                ws.cell(r, 3 + j, v).font = Font(italic=True)
                grand[j] += v
            r += 2
        ws.cell(r, 2, "TOTAL").font = Font(bold=True)
        for j, v in enumerate(grand):
            ws.cell(r, 3 + j, v)
        ws.column_dimensions["B"].width = 24

    ws = wb.create_sheet("Pack sizes")
    ws.append(["SKU", "Description", "Category", "Units per case"])
    for s in sorted(skus, key=lambda s: s["code"]):
        ws.append([s["code"], s["desc"], s["cat"], s["pack"]])
    fixed = datetime(2026, 12, 1, 9, 0, 0)
    wb.properties.created = fixed
    wb.properties.modified = fixed
    wb.properties.creator = "inventory control"
    path = os.path.join(OUT, "inventory_nov2026.xlsx")
    wb.save(path)
    normalize_xlsx(path)

    # naive variants for the rationale
    by_line = {}
    for o in orders:  # latest revision per (order, wh, sku) line instead of per order
        for wh, code, q, u in o["lines"]:
            k = (o["order"], wh, code)
            if k not in by_line or o["rev"] > by_line[k][0]:
                by_line[k] = (o["rev"], o["status"], o["ship"], q, u)
    dem_line = {}
    for (oid_, wh, code), (rev, st, ship, q, u) in by_line.items():
        if st == "cancelled" or ship.month != 11:
            continue
        dem_line[(wh, code)] = dem_line.get((wh, code), 0) + (q * pack[code] if u == "CS" else q)

    def east_swapped_supply(key):
        if key not in stock:
            return 0
        p = pack[key[1]]
        if key[0] == "EST":
            return sum(u * p + c for c, u in stock[key].values())
        return supply(key)

    def fmt(s):
        return ",".join(k for _, k in s[:5])

    print("# top 8:", short[:8])
    print("# naive all revisions:", fmt(top5(demand_of(orders))))
    print("# naive per-line latest:", fmt(top5(dem_line)))
    print("# naive CS as units:", fmt(top5(demand_of(latest.values(), count_cs=False))))
    print("# naive web dates only (edi dd/mm parsed as mm/dd):",
          fmt(top5(demand_of([o for o in latest.values() if o["channel"] == "web" or o["ship"].day <= 12 and date(2026, o["ship"].day, o["ship"].month).month == 11]))))
    print("# naive East cases/units not swapped:", fmt(top5(dem, east_swapped_supply)))
    print("# naive East missing (numeric SKU not matched):",
          fmt(top5(dem, lambda k: 0 if k[0] == "EST" else supply(k))))
    print(fmt(short))


if __name__ == "__main__":
    main()
