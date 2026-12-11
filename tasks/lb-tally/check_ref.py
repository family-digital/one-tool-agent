"""Independent re-computation of the TALLY queries with the csv and decimal modules, sharing no code with
solution.py (no parser: each query is translated by hand). Compares output texts byte for byte.
Run from the task folder: python -I check_ref.py"""
import datetime
import functools
import hashlib
import os
import sys
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP, getcontext


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
getcontext().prec = 80
TB = os.path.join(HERE, "data", "tables")


def load(name):
    import csv
    with open(os.path.join(TB, name + ".csv"), newline="") as f:
        rd = csv.reader(f)
        header = [h.split(":") for h in next(rd)]
        rows = []
        for rec in rd:
            row = {}
            for (n, t), v in zip(header, rec):
                if v == "":
                    row[n] = None
                elif t == "int":
                    row[n] = int(v)
                elif t == "dec":
                    row[n] = Decimal(v)
                elif t == "date":
                    row[n] = datetime.date.fromisoformat(v)
                elif t == "bool":
                    row[n] = v == "true"
                else:
                    row[n] = v
            rows.append(row)
    return rows


def fmt(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Decimal):
        s = format(v, "f")
        if s.startswith("-") and Decimal(s) == 0:
            s = s[1:]
        return s
    if isinstance(v, datetime.date):
        return v.isoformat()
    return str(v)


def output(cols, rows):
    text = "|".join(cols) + "\n" + "".join("|".join(fmt(r[c]) for c in cols) + "\n" for r in rows)
    return text


def q6(x):
    return x.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)


def div(a, b):
    a, b = Decimal(a), Decimal(b)
    if b == 0:
        return None
    return q6(a / b)


def mul(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return a * b
    r = Decimal(a) * Decimal(b)
    if -r.as_tuple().exponent > 6:
        r = q6(r)
    return r


def rnd(x, n):
    if isinstance(x, int):
        return x
    return x.quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP)


def coll(v):
    """sort key for the collation: (is_not_null, lowered, original) for text; value otherwise"""
    if v is None:
        return (0,)
    if isinstance(v, str):
        return (1, v.lower(), v)
    return (1, v)


def sort_rows(rows, keys):
    out = list(rows)
    for k, desc in reversed(keys):
        out.sort(key=lambda r: coll(r[k]), reverse=desc)  # Python sort is stable, also with reverse=True
    return out


def dsum(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    if all(isinstance(v, int) for v in vals):
        return sum(vals)
    return sum((Decimal(v) for v in vals), Decimal(0)) + Decimal(0).scaleb(-max(
        -Decimal(v).as_tuple().exponent for v in vals))


def gkey(v):
    if isinstance(v, (int, Decimal)) and not isinstance(v, bool):
        return ("n", Decimal(v).normalize())
    return ("o", v)


def group(rows, keyf):
    groups = {}
    order = []
    for r in rows:
        k = tuple(gkey(x) for x in keyf(r))
        if k not in groups:
            groups[k] = (keyf(r), [])
            order.append(k)
        groups[k][1].append(r)
    return [groups[k] for k in order]


def lower_median(vals):
    vals = sorted([v for v in vals if v is not None], key=coll)
    return vals[(len(vals) + 1) // 2 - 1] if vals else None


def first_max(vals, smallest=False):
    best = None
    for v in vals:
        if v is None:
            continue
        if best is None or (coll(v) < coll(best) if smallest else coll(v) > coll(best)):
            best = v
    return best


def add_months(d, n):
    mi = d.year * 12 + d.month - 1 + n
    y, m = divmod(mi, 12)
    m += 1
    last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(y, m, min(d.day, last))


orders, customers, products, returns, targets = (load(n) for n in
                                                 ("orders", "customers", "products", "returns", "targets"))
EXPECT = {}

# q01
rows = [dict(p) for p in products if p["category"] in ("tools", "garden") and p["active"]]
for p in rows:
    p["margin"] = p["price"] - p["cost"]
    p["pct"] = rnd(mul(div(p["margin"], p["price"]), 100), 1)
EXPECT["q01_margins"] = output(["sku", "category", "price", "cost", "margin", "pct"],
                               sort_rows(rows, [("margin", True), ("sku", False)]))

# q02
rows = [dict(o) for o in orders if datetime.date(2024, 3, 1) <= o["ordered"] < datetime.date(2024, 4, 1)
        and o["status"] != "cancelled"]
for o in rows:
    o["gross"] = mul(o["qty"], o["unit_price"])
    disc = o["discount"] if o["discount"] is not None else 0
    o["net"] = rnd(mul(o["gross"], 1 - disc), 2)
    o["wait"] = (o["shipped"] - o["ordered"]).days if o["shipped"] else None
EXPECT["q02_march"] = output(["oid", "cust", "sku", "qty", "gross", "discount", "net", "wait"],
                             sort_rows(rows, [("ordered", False), ("oid", False)]))

# q03
cust_by_id = {}
for c in customers:
    cust_by_id.setdefault(c["id"], []).append(c)
rows = []
for o in orders:
    if o["status"] in ("shipped", "returned"):
        for c in cust_by_id.get(o["cust"], []):
            r = dict(o)
            r.update(c)
            r["yr"] = o["ordered"].year
            r["amount"] = mul(o["qty"], o["unit_price"])
            rows.append(r)
out = []
for (reg, yr), g in group(rows, lambda r: (r["region"], r["yr"])):
    amts = [r["amount"] for r in g]
    out.append({"region": reg, "yr": yr, "orders": len(g), "buyers": len({r["cust"] for r in g}),
                "revenue": dsum(amts), "avg_amount": q6(sum(amts) / len(amts)), "biggest": first_max(amts)})
EXPECT["q03_region_year"] = output(["region", "yr", "orders", "buyers", "revenue", "avg_amount", "biggest"],
                                   sort_rows(out, [("region", False), ("yr", True)]))

# q04
rows = []
for c in customers:
    r = dict(c)
    clean = c["name"].strip(" ")
    r["clean"] = clean
    r["first3"] = clean[0:3]
    r["edge"] = clean[0:2]
    start = len(clean) - 2
    r["tail"] = clean[max(start, 1) - 1:start + 9]
    r["shout"] = clean.replace(" ", "_").upper()
    r["n"] = len(c["name"])
    if "x" not in clean.lower():
        rows.append(r)
seen = set()
dist = []
for r in rows:
    if r["clean"] not in seen:
        seen.add(r["clean"])
        dist.append(r)
EXPECT["q04_names"] = output(["id", "clean", "first3", "edge", "tail", "shout", "n"],
                             sort_rows(dist, [("clean", False), ("id", True)]))

# q05


def k_not(a):
    return None if a is None else (not a)


rows = [o for o in orders if o["channel"] is not None and o["channel"] != "phone"]
out = []
for (st,), g in group(rows, lambda r: (r["status"],)):
    def big(o):
        return None if o["discount"] is None else o["discount"] > Decimal("0.1")

    def webu(o):
        return True if o["channel"] == "web" else None  # channel never null here; list holds a null

    def mid(o):
        d = o["discount"]
        return None if d is None else (Decimal("0.05") <= d <= Decimal("0.1"))

    def notp(o):
        return False if o["status"] == "pending" else None
    out.append({"status": st, "n": len(g), "with_disc": sum(o["discount"] is not None for o in g),
                "big": sum(big(o) is True for o in g), "not_big": sum(k_not(big(o)) is True for o in g),
                "unknown_big": sum(big(o) is None for o in g), "web_u": sum(webu(o) is True for o in g),
                "web_u_null": sum(webu(o) is None for o in g), "mid_n": sum(mid(o) is True for o in g),
                "np_null": sum(notp(o) is None for o in g), "np_true": sum(notp(o) is True for o in g)})
EXPECT["q05_three_valued"] = output(["status", "n", "with_disc", "big", "not_big", "unknown_big", "web_u",
                                     "web_u_null", "mid_n", "np_null", "np_true"], sort_rows(out, [("status", False)]))

# q06
rows = [dict(o) for o in orders if o["status"] != "cancelled" and o["qty"] > 0]
for o in rows:
    o["total"] = mul(o["qty"], o["unit_price"])
by_cust = {}
for i, o in enumerate(rows):
    by_cust.setdefault(o["cust"], []).append(i)
for c, idx in by_cust.items():
    w = sorted(idx, key=lambda i: -rows[i]["total"])  # stable
    for pos, i in enumerate(w):
        rows[i]["rk"] = 1 + sum(1 for j in w[:pos] if rows[j]["total"] != rows[i]["total"])
        rows[i]["drk"] = len({rows[j]["total"] for j in w[:pos + 1]})
        rows[i]["cnt"] = len(w)
        rows[i]["tot"] = dsum([rows[j]["total"] for j in w])
    w2 = sorted(idx, key=lambda i: (rows[i]["ordered"], rows[i]["oid"]))
    for pos, i in enumerate(w2):
        rows[i]["run"] = dsum([rows[j]["total"] for j in w2[:pos + 1]])
        rows[i]["prev_total"] = rows[w2[pos - 1]]["total"] if pos > 0 else None
        rows[i]["next_day"] = rows[w2[pos + 1]]["ordered"] if pos + 1 < len(w2) else None
rows = [o for o in rows if o["rk"] <= 3]
for o in rows:
    o["share"] = rnd(mul(div(o["total"], o["tot"]), 100), 2)
rows = sort_rows(rows, [("cust", False), ("rk", False), ("oid", False)])[:80]
EXPECT["q06_ranking"] = output(["cust", "oid", "ordered", "total", "rk", "drk", "cnt", "run", "prev_total",
                                "next_day", "share"], rows)

# q07
refunds = []
for (oid,), g in group(returns, lambda r: (r["oid"],)):
    rs = [r["reason"] for r in g if r["reason"] is not None]
    refunds.append({"oid": oid, "refund": dsum([r["refund"] for r in g]), "pieces": len(g),
                    "why": "/".join(rs) if rs else None})
ret = []
for o in orders:
    if o["status"] != "returned":
        continue
    m = [f for f in refunds if f["oid"] == o["oid"]]
    if not m:
        m = [{"oid": None, "refund": None, "pieces": None, "why": None}]
    for f in m:
        r = dict(o)
        r.update({"refunds_oid": f["oid"], "refund": f["refund"] if f["refund"] is not None else Decimal("0.00"),
                  "pieces": f["pieces"], "why": f["why"]})
        ret.append(r)
summ = []
for (cust,), g in group(ret, lambda r: (r["cust"],)):
    whys = [r["why"] for r in g if r["why"] is not None]
    summ.append({"cust": cust, "n": len(g), "refunded": dsum([r["refund"] for r in g]),
                 "pieces": dsum([r["pieces"] if r["pieces"] is not None else 0 for r in g]),
                 "med_qty": lower_median([r["qty"] for r in g]), "reasons": "; ".join(whys) if whys else None,
                 "last_ret": first_max([r["ordered"] for r in g]),
                 "clash": sum(r["refunds_oid"] is not None for r in g)})
rows = [s for s in summ if s["refunded"] > 50]
EXPECT["q07_refunds"] = output(["cust", "n", "refunded", "pieces", "med_qty", "reasons", "last_ret", "clash"],
                               sort_rows(rows, [("refunded", True), ("cust", False)])[:25])

# q08
lines = []
for o in orders:
    if o["qty"] > 0:
        r = dict(o)
        qp = div(o["unit_price"], 4)
        r["r_away"] = rnd(qp, 2)
        r["r_even"] = qp.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
        d = o["discount"] if o["discount"] is not None else 0
        r["tiny"] = mul(mul(o["unit_price"], d), d)
        lines.append(r)
out = []
for (disc,), g in group(lines, lambda r: (r["discount"],)):
    sq = dsum([r["qty"] for r in g])
    mn = first_max([r["unit_price"] for r in g], smallest=True)
    z = mul(mn, 0)
    out.append({"discount": disc, "n": len(g),
                "away_minus_even": dsum([r["r_away"] for r in g]) - dsum([r["r_even"] for r in g]),
                "tiny_sum": dsum([r["tiny"] for r in g]),
                "mean_price": q6(dsum([r["unit_price"] for r in g]) / len(g)),
                "per_unit": div(dsum([mul(r["unit_price"], r["qty"]) for r in g]), sq),
                "floor_mix": sum(r["qty"] // 5 for r in g) - sum(r["qty"] % -5 for r in g),
                "zero_check": -z})
EXPECT["q08_decimals"] = output(["discount", "n", "away_minus_even", "tiny_sum", "mean_price", "per_unit",
                                 "floor_mix", "zero_check"], sort_rows(out, [("discount", True)]))

# q09
rows = []
for o in orders:
    if o["shipped"] is None:
        continue
    r = dict(o)
    r["wait"] = (o["shipped"] - o["ordered"]).days
    r["due"] = add_months(o["ordered"], 1)
    r["wd"] = o["shipped"].isoweekday()
    r["ms"] = o["ordered"].replace(day=1)
    rows.append(r)
out = []
for (ms,), g in group(rows, lambda r: (r["ms"],)):
    out.append({"ms": ms, "n": len(g), "late_n": sum(r["wait"] > 5 for r in g),
                "weekend": sum(r["wd"] >= 6 for r in g), "max_wait": max(r["wait"] for r in g),
                "med_wait": lower_median([r["wait"] for r in g]), "last_due": max(r["due"] for r in g),
                "first_ship": min(r["shipped"] for r in g),
                "back": min(add_months(r["ordered"], -13) for r in g)})
out = [r for r in out if r["n"] >= 20]
EXPECT["q09_dates"] = output(["ms", "n", "late_n", "weekend", "max_wait", "med_wait", "last_due", "first_ship",
                              "back"], sort_rows(out, [("ms", True)])[:12])

# q10
rows = []
for o in orders:
    code = "bulk" if o["qty"] > 9 else o["qty"]
    label = o["channel"] if o["channel"] is not None else "ch" + str(o["oid"] % 7)
    if not (o["qty"] > 9 or code > 6):
        continue
    if o["status"] == "returned" and (o["qty"] > 9 or code * 2 > 15 or label == "web"):
        rows.append({"oid": o["oid"], "qty": o["qty"], "code": code, "label": label, "status": o["status"]})
EXPECT["q10_guarded"] = output(["oid", "qty", "code", "label", "status"], sort_rows(rows, [("oid", False)]))

# q11
act = {}
for (cust,), g in group([o for o in orders if o["status"] != "cancelled"], lambda r: (r["cust"],)):
    act[cust] = {"spent": dsum([mul(o["qty"], o["unit_price"]) for o in g]),
                 "last_order": first_max([o["ordered"] for o in g])}
rows = []
for c in customers:
    ref = next((x for x in customers if c["referrer"] is not None and x["id"] == c["referrer"]), None)
    a = act.get(c["id"], {"spent": None, "last_order": None})
    yr = (a["last_order"] or c["joined"]).year
    t = next((x for x in targets if c["region"] is not None and x["region"] == c["region"] and x["year"] == yr), None)
    r = {"id": c["id"], "name": c["name"], "ref_name": ref["name"] if ref else None,
         "ref_region": ref["region"] if ref else None, "region": c["region"],
         "targets_region": t["region"] if t else None, "spent": a["spent"], "target": t["target"] if t else None}
    r["ratio"] = None
    if r["spent"] is not None and r["target"] is not None:
        r["ratio"] = rnd(mul(div(r["spent"], r["target"]), 1000), 3)
    rows.append(r)
EXPECT["q11_referrals"] = output(["id", "name", "ref_name", "ref_region", "region", "targets_region", "spent",
                                  "target", "ratio"], sort_rows(rows, [("ratio", True), ("id", False)]))


def main():
    import solution as S
    tables = S.load_tables(TB)
    bad = 0
    for name, want in EXPECT.items():
        with open(os.path.join(HERE, "data", "queries", name + ".tq")) as f:
            ans, got = S.run_query(f.read(), tables)
        ok = got == want
        bad += not ok
        rows = want.count("\n") - 1
        wans = f"{rows}:{hashlib.sha256(want.encode()).hexdigest()[:16]}"
        print("ok " if ok else "BAD", name, ans, wans)
        if not ok:
            for a, b in zip(want.split("\n"), (got or "").split("\n")):
                if a != b:
                    print("  want:", a)
                    print("  got: ", b)
                    break
    print("FAILURES:", bad)


main()
