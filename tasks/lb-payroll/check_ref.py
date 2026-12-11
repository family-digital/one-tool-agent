"""Second, independently written implementation of the payroll code, compared line by line with
solution.py on every example and case. Differences from solution.py on purpose: Decimal with
explicit quantize instead of Fraction; shifts scanned minute by minute; bracket tax via
cumulative band table; per-day state instead of per-week helper. Run: python -I check_ref.py"""
import csv
import datetime as dt
import os
import sys
from decimal import Decimal as Dec, ROUND_HALF_UP, ROUND_DOWN, getcontext

getcontext().prec = 60
HERE = os.path.dirname(os.path.abspath(__file__))
C = Dec("0.01")
HOL = {dt.date(2025, 1, 20), dt.date(2025, 2, 17), dt.date(2025, 5, 26), dt.date(2025, 7, 4), dt.date(2025, 9, 1),
       dt.date(2025, 10, 11), dt.date(2025, 11, 11), dt.date(2025, 11, 27), dt.date(2025, 12, 25)}


def r2(x):
    return Dec(x).quantize(C, rounding=ROUND_HALF_UP)


def fl2(x):
    return Dec(x).quantize(C, rounding=ROUND_DOWN)


def periods():
    out = []
    s = dt.date(2025, 1, 6)
    for k in range(26):
        st = s + dt.timedelta(days=14 * k)
        out.append((f"P{k + 1:02d}", st, st + dt.timedelta(days=13), st + dt.timedelta(days=18)))
    return out


def tax_annual(x, filing):
    bands = {"SINGLE": [(12000, "0.08"), (45000, "0.13"), (110000, "0.21"), (200000, "0.27"), (None, "0.33")],
             "JOINT": [(24000, "0.08"), (90000, "0.13"), (220000, "0.21"), (400000, "0.27"), (None, "0.33")]}[filing]
    t = Dec(0)
    prev = Dec(0)
    for top, rate in bands:
        top = x if top is None else min(x, Dec(top))
        if top > prev:
            t += (top - prev) * Dec(rate)
        prev = Dec(top) if top is not None else prev
        if x <= prev:
            break
    return t


def shift(d, a, b):
    s = int(a[:2]) * 60 + int(a[3:])
    e = int(b[:2]) * 60 + int(b[3:])
    if e <= s:
        e += 1440
    night = sum(1 for m in range(s, e) if (m % 1440) >= 1320 or (m % 1440) < 360)
    dur = e - s
    brk = 0 if dur <= 360 else 30 if dur <= 600 else 60
    day_part = dur - night
    from_night = max(0, brk - day_part)
    return Dec(dur - brk) / 60, Dec(night - from_night) / 60


def run(folder):
    with open(os.path.join(folder, "employees.csv")) as f:
        emps = sorted(csv.DictReader(f), key=lambda e: e["id"])
    with open(os.path.join(folder, "timesheet.csv")) as f:
        ts = list(csv.DictReader(f))
    with open(os.path.join(folder, "events.csv")) as f:
        evs = list(csv.DictReader(f))
    out = []
    total = Dec(0)
    P = periods()
    st = {}
    for e in emps:
        mine = [x for x in evs if x["emp"] == e["id"]]
        st[e["id"]] = dict(sick=Dec(e["sick_bal"]), vac=Dec(e["vac_bal"]), arr=Dec(0), pen=Dec(0), wages=Dec(0),
                           credit={x["ref"]: Dec(x["amount"]) for x in mine if x["kind"] == "CREDIT"},
                           loan={x["ref"]: Dec(x["amount"]) for x in mine if x["kind"] == "LOAN"}, hist=[])
    for (pn, ps, pe, pay) in P:
        pdays = [ps + dt.timedelta(days=i) for i in range(14)]
        for e in emps:
            hired = dt.date.fromisoformat(e["hired"])
            term = dt.date.fromisoformat(e["terminated"]) if e["terminated"] else dt.date(2100, 1, 1)

            def emp_on(d):
                return hired <= d <= term
            if not any(emp_on(d) for d in pdays):
                continue
            s = st[e["id"]]
            mine = [x for x in evs if x["emp"] == e["id"]]
            raise_ev = next((x for x in mine if x["kind"] == "RAISE"), None)
            rate = Dec(e["rate"])
            if raise_ev and dt.date.fromisoformat(raise_ev["date"]) <= ps and \
                    dt.date.fromisoformat(raise_ev["entered"]) <= pay:
                rate = Dec(raise_ev["rate"])
            rows = [x for x in ts if x["emp"] == e["id"] and ps <= dt.date.fromisoformat(x["date"]) <= pe]
            hourly = e["pay_type"] == "HOURLY"
            day_h = {d: Dec(0) for d in pdays}
            night = Dec(0)
            for x in rows:
                if x["kind"] == "WORK":
                    ph, nh = shift(x["date"], x["start"], x["end"])
                    day_h[dt.date.fromisoformat(x["date"])] += ph
                    night += nh
            reg = o15 = o2 = holh = Dec(0)
            for w in (pdays[:7], pdays[7:]):
                week_reg = Dec(0)
                seventh = all(day_h[d] > 0 for d in w) and w[6] not in HOL
                for d in w:
                    h = day_h[d]
                    if d in HOL:
                        holh += h
                    elif seventh and d == w[6]:
                        o15 += min(h, Dec(8))
                        o2 += max(h - 8, Dec(0))
                    else:
                        week_reg += min(h, Dec(8))
                        if h > 8:
                            o15 += min(h - 8, Dec(4))
                        if h > 12:
                            o2 += h - 12
                if week_reg > 40:
                    o15 += week_reg - 40
                    week_reg = Dec(40)
                reg += week_reg
            req = {"SICK": Dec(0), "VAC": Dec(0), "UNPAID": Dec(0)}
            for x in rows:
                if x["kind"] in req:
                    req[x["kind"]] += Dec(x["hours"])
            ps_h = min(req["SICK"], s["sick"])
            pv_h = min(req["VAC"], s["vac"])
            s["sick"] -= ps_h
            s["vac"] -= pv_h
            u = req["UNPAID"] + req["SICK"] - ps_h + req["VAC"] - pv_h
            kh = len([d for d in pdays if d in HOL and d.weekday() <= 4 and emp_on(d)])
            wd = len([d for d in pdays if d.weekday() <= 4 and emp_on(d)])
            L = {}
            if hourly:
                L["REG"] = r2(reg * rate)
                L["OT"] = r2(o15 * rate * Dec("1.5") + o2 * rate * 2)
                L["HOL"] = r2(holh * rate * Dec("1.5"))
                L["HOLALLOW"] = r2(8 * kh * rate)
                L["NIGHT"] = r2(night * Dec("1.75"))
                L["SICK"] = r2(ps_h * rate)
                L["VAC"] = r2(pv_h * rate)
                wgt = reg + Dec("1.5") * o15 + 2 * o2 + Dec("1.5") * holh + 8 * kh + ps_h + pv_h
            else:
                L["SALARY"] = r2(rate * wd / 260 - rate * u / 2080)
                wgt = Dec(wd) / 260 - u / 2080
            s["hist"].append((ps, pay, rate, wgt))
            retro = Dec(0)
            if raise_ev:
                ent = dt.date.fromisoformat(raise_ev["entered"])
                eff = dt.date.fromisoformat(raise_ev["date"])
                first_q = next((pp for pp in P if pp[3] >= ent), None)
                if first_q and first_q[0] == pn:
                    tot = sum(((Dec(raise_ev["rate"]) - used) * wg for (a, b, used, wg) in s["hist"]
                               if a >= eff and b < ent), Dec(0))
                    retro = r2(tot)
            L["RETRO"] = retro
            L["BONUS"] = sum((Dec(x["amount"]) for x in mine if x["kind"] == "BONUS"
                              and ps <= dt.date.fromisoformat(x["date"]) <= pe), Dec(0))
            worked = reg + o15 + o2 + holh
            if hourly:
                sacc = (worked / 30).quantize(C, rounding=ROUND_DOWN)
            else:
                sacc = Dec("1.85") if wd == 10 and all(emp_on(d) for d in pdays if d.weekday() <= 4) else Dec(0)
            vacc = (Dec(4) if (pe - hired).days >= 365 else Dec(3)) if emp_on(pe) else Dec(0)
            s["sick"] = min(s["sick"] + sacc, Dec(48))
            s["vac"] = min(s["vac"] + vacc, Dec(160))
            L["VACPAYOUT"] = Dec(0)
            if ps <= term <= pe:
                L["VACPAYOUT"] = r2(s["vac"] * (rate if hourly else rate / 2080))
                s["vac"] = Dec(0)
            gross = sum(L.values(), Dec(0))
            regular = gross - L["BONUS"]
            pensionable = sum(L.get(k, Dec(0)) for k in ("REG", "OT", "HOL", "HOLALLOW", "SICK", "VAC", "SALARY",
                                                          "RETRO"))
            pen = min(r2(pensionable * Dec(e["pension_pct"]) / 100), Dec(6000) - s["pen"])
            pen = max(pen, Dec(0))
            due = {"NONE": Dec(0), "SINGLE": Dec("48.00"), "FAMILY": Dec("131.50")}[e["health"]] + s["arr"]
            health = min(due, regular - pen)
            s["arr"] = due - health
            taxable = regular - pen - health
            ann = taxable * 26 - 4300 * int(e["allowances"]) - (15000 if e["filing"] == "SINGLE" else 30000)
            inc = r2(tax_annual(ann, e["filing"]) / 26) if ann > 0 else Dec(0)
            btax = r2(L["BONUS"] * Dec("0.19"))
            c = gross - health
            W = s["wages"]
            soc = r2(Dec("0.062") * (min(W + c, Dec(168000)) - min(W, Dec(168000))))
            med = r2(Dec("0.0145") * c + Dec("0.009") * (max(W + c, Dec(200000)) - max(W, Dec(200000))))
            loc = r2(Dec("0.015") * (taxable + L["BONUS"])) if e["local"] == "Y" else Dec(0)
            disp = gross - inc - btax - soc - med - loc
            left = fl2(disp * Dec("0.5"))
            childs = []
            for x in sorted([x for x in mine if x["kind"] == "CHILD"], key=lambda x: (x["date"], x["ref"])):
                if dt.date.fromisoformat(x["date"]) <= pe:
                    t = min(Dec(x["amount"]), left)
                    left -= t
                    childs.append(t)
            lim = max(Dec(0), min(fl2(disp * Dec("0.25")), max(Dec(0), disp - Dec("435.00"))) - sum(childs, Dec(0)))
            creds = []
            for x in sorted([x for x in mine if x["kind"] == "CREDIT"], key=lambda x: (x["date"], x["ref"])):
                if dt.date.fromisoformat(x["date"]) <= pe and s["credit"][x["ref"]] > 0:
                    t = min(s["credit"][x["ref"]], lim)
                    lim -= t
                    creds.append([x["ref"], t])
            uni = min(r2(Dec("0.0125") * (L.get("REG", Dec(0)) + L.get("SALARY", Dec(0)))), Dec(30)) \
                if e["union"] == "Y" else Dec(0)
            loans = []
            for x in sorted([x for x in mine if x["kind"] == "LOAN"], key=lambda x: (x["date"], x["ref"])):
                if dt.date.fromisoformat(x["date"]) <= pe and s["loan"][x["ref"]] > 0:
                    loans.append([x["ref"], min(Dec(x["rate"]), s["loan"][x["ref"]])])
            fixed = gross - pen - health - inc - btax - soc - med - loc
            net = fixed - sum(childs, Dec(0)) - sum(t for _, t in creds) - uni - sum(t for _, t in loans)
            if net < 0:
                need = -net
                for item in loans[::-1]:
                    k = min(item[1], need)
                    item[1] -= k
                    need -= k
                k = min(uni, need)
                uni -= k
                need -= k
                for item in creds[::-1]:
                    k = min(item[1], need)
                    item[1] -= k
                    need -= k
                for i in range(len(childs) - 1, -1, -1):
                    k = min(childs[i], need)
                    childs[i] -= k
                    need -= k
                if need > 0:
                    health -= need
                    s["arr"] += need
                    need = Dec(0)
                net = gross - pen - health - inc - btax - soc - med - loc - sum(childs, Dec(0)) \
                    - sum(t for _, t in creds) - uni - sum(t for _, t in loans)
            for ref, t in creds:
                s["credit"][ref] -= t
            for ref, t in loans:
                s["loan"][ref] -= t
            s["pen"] += pen
            s["wages"] += c
            vals = {"H_REG": reg, "H_OT15": o15, "H_OT2": o2, "H_HOL": holh, "H_NIGHT": night}
            vals.update(L)
            vals.update(GROSS=gross, PENSION=pen, HEALTH=health, INCOME=inc, BONUSTAX=btax, SOC=soc, MED=med,
                        LOCAL=loc, CHILD=sum(childs, Dec(0)), CREDIT=sum(t for _, t in creds), UNION=uni,
                        LOAN=sum(t for _, t in loans), NET=net, ER_PENSION=r2(pen / 2), SICKBAL=s["sick"],
                        VACBAL=s["vac"])
            for code in ["H_REG", "H_OT15", "H_OT2", "H_HOL", "H_NIGHT", "REG", "OT", "HOL", "HOLALLOW", "NIGHT",
                         "SICK", "VAC", "SALARY", "RETRO", "BONUS", "VACPAYOUT", "GROSS", "PENSION", "HEALTH",
                         "INCOME", "BONUSTAX", "SOC", "MED", "LOCAL", "CHILD", "CREDIT", "UNION", "LOAN", "NET",
                         "ER_PENSION", "SICKBAL", "VACBAL"]:
                v = vals.get(code, Dec(0))
                if not hourly and code in ("H_REG", "H_OT15", "H_OT2", "H_HOL", "H_NIGHT"):
                    v = Dec(0)
                if v != 0 or code in ("GROSS", "NET", "SICKBAL", "VACBAL"):
                    out.append(f"{pn}|{e['id']}|{code}|{Dec(v).quantize(C)}\n")
            total += net
    return "".join(out)


def main():
    sys.path.insert(0, HERE)
    import solution as S
    bad = 0
    for grp in ("examples", "cases"):
        base = os.path.join(HERE, "data", grp)
        for name in sorted(os.listdir(base)):
            folder = os.path.join(base, name)
            mine = run(folder)
            ans, ref = S.run_case(folder)
            ok = mine == ref
            bad += not ok
            print("ok " if ok else "BAD", name, ans, len(ref.splitlines()), "lines")
            if not ok:
                a, b = mine.splitlines(), ref.splitlines()
                for i, (x, y) in enumerate(zip(a, b)):
                    if x != y:
                        print("   line", i, "check:", x, " ref:", y)
                        break
                else:
                    print("   lengths differ", len(a), len(b))
    print("FAILURES:", bad)


main()
