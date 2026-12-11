"""Reference implementation of the Marrow County Payroll Code (data/SPEC.md).

Run from the task folder:  python -I solution.py   -> one JSON line, one key per case.
make_data.py imports this module to produce the examples' registers.
"""
import csv
import datetime
import hashlib
import json
import os
from fractions import Fraction as F

D = datetime.date
P01 = D(2025, 1, 6)
HOLIDAYS = {D(2025, 1, 20), D(2025, 2, 17), D(2025, 5, 26), D(2025, 7, 4), D(2025, 9, 1), D(2025, 10, 11),
            D(2025, 11, 11), D(2025, 11, 27), D(2025, 12, 25)}
PREMIUM = {"NONE": F(0), "SINGLE": F("48.00"), "FAMILY": F("131.50")}
STD = {"SINGLE": 15000, "JOINT": 30000}
BRACKETS = {
    "SINGLE": [(0, "0.08"), (12000, "0.13"), (45000, "0.21"), (110000, "0.27"), (200000, "0.33")],
    "JOINT": [(0, "0.08"), (24000, "0.13"), (90000, "0.21"), (220000, "0.27"), (400000, "0.33")],
}
ORDER = ["H_REG", "H_OT15", "H_OT2", "H_HOL", "H_NIGHT", "REG", "OT", "HOL", "HOLALLOW", "NIGHT", "SICK", "VAC",
         "SALARY", "RETRO", "BONUS", "VACPAYOUT", "GROSS", "PENSION", "HEALTH", "INCOME", "BONUSTAX", "SOC",
         "MED", "LOCAL", "CHILD", "CREDIT", "UNION", "LOAN", "NET", "ER_PENSION", "SICKBAL", "VACBAL"]
ALWAYS = {"GROSS", "NET", "SICKBAL", "VACBAL"}


def rnd(x):
    """round half up to cents (x >= 0 in this code; implemented as half away from zero)."""
    x = F(x)
    sign = -1 if x < 0 else 1
    c = abs(x) * 100
    q = c.numerator // c.denominator
    if c - q >= F(1, 2):
        q += 1
    return F(sign * q, 100)


def floor_c(x):
    c = F(x) * 100
    return F(c.numerator // c.denominator, 100)


def fmt2(x):
    x = F(x)
    c = x * 100
    assert c.denominator == 1, x
    n = c.numerator
    sign = "-" if n < 0 else ""
    n = abs(n)
    return f"{sign}{n // 100}.{n % 100:02d}"


class Period:
    def __init__(self, k):
        self.k = k
        self.name = f"P{k:02d}"
        self.start = P01 + datetime.timedelta(days=14 * (k - 1))
        self.end = self.start + datetime.timedelta(days=13)
        self.pay = self.end + datetime.timedelta(days=5)
        self.days = [self.start + datetime.timedelta(days=i) for i in range(14)]
        self.working = [d for d in self.days if d.weekday() < 5]


PERIODS = [Period(k) for k in range(1, 27)]


def parse_date(s):
    return D.fromisoformat(s) if s else None


def load_case(folder):
    def rows(name):
        with open(os.path.join(folder, name), newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    emps = []
    for r in rows("employees.csv"):
        emps.append({
            "id": r["id"], "type": r["pay_type"], "rate": F(r["rate"]), "hired": parse_date(r["hired"]),
            "terminated": parse_date(r["terminated"]), "filing": r["filing"], "allow": int(r["allowances"]),
            "pct": F(r["pension_pct"]), "health": r["health"], "union": r["union"] == "Y",
            "local": r["local"] == "Y", "sick": F(r["sick_bal"]), "vac": F(r["vac_bal"]),
        })
    ts = rows("timesheet.csv")
    ev = rows("events.csv")
    return emps, ts, ev


def employed(e, d):
    return e["hired"] <= d and (e["terminated"] is None or d <= e["terminated"])


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def shift_hours(start, end):
    s = minutes(start)
    t = minutes(end)
    if t <= s:
        t += 1440
    dur = t - s
    brk = 0 if dur <= 360 else (30 if dur <= 600 else 60)
    night = 0
    for a, b in ((-120, 360), (1320, 1800)):
        night += max(0, min(t, b) - max(s, a))
    paid = dur - brk
    nh = night - max(0, brk - (dur - night))
    return F(paid, 60), F(nh, 60)


def classify_week(days, h):
    """days: 7 dates Mon..Sun; h: dict date->hours. Returns (reg, ot15, ot2, hol)."""
    reg = ot15 = ot2 = hol = F(0)
    rest = []
    for d in days:
        if d in HOLIDAYS:
            hol += h.get(d, 0)
        else:
            rest.append(d)
    sunday = days[6]
    if all(h.get(d, 0) > 0 for d in days) and sunday not in HOLIDAYS:
        x = h[sunday]
        ot15 += min(x, 8)
        ot2 += max(x - 8, 0)
        rest.remove(sunday)
    week_reg = F(0)
    for d in rest:
        x = F(h.get(d, 0))
        week_reg += min(x, 8)
        ot15 += min(max(x - 8, 0), 4)
        ot2 += max(x - 12, 0)
    if week_reg > 40:
        ot15 += week_reg - 40
        week_reg = F(40)
    reg += week_reg
    return reg, ot15, ot2, hol


def income_tax(taxable, e):
    annual = taxable * 26 - 4300 * e["allow"] - STD[e["filing"]]
    if annual <= 0:
        return F(0)
    br = BRACKETS[e["filing"]]
    tax = F(0)
    for i, (lo, rate) in enumerate(br):
        hi = br[i + 1][0] if i + 1 < len(br) else None
        if annual > lo:
            top = annual if hi is None else min(annual, hi)
            tax += (top - lo) * F(rate)
    return rnd(tax / 26)


def run_case(folder):
    emps, ts, ev = load_case(folder)
    emps.sort(key=lambda e: e["id"])
    by_emp_ts = {}
    for r in ts:
        by_emp_ts.setdefault(r["emp"], []).append(r)
    by_emp_ev = {}
    for r in ev:
        by_emp_ev.setdefault(r["emp"], []).append(r)
    state = {}
    for e in emps:
        evs = by_emp_ev.get(e["id"], [])
        raise_ev = [x for x in evs if x["kind"] == "RAISE"]
        assert len(raise_ev) <= 1
        st = {
            "sick": e["sick"], "vac": e["vac"], "arrears": F(0), "pension_ytd": F(0), "wages_ytd": F(0),
            "raise": (parse_date(raise_ev[0]["date"]), parse_date(raise_ev[0]["entered"]), F(raise_ev[0]["rate"]))
            if raise_ev else None,
            "bonus": [(parse_date(x["date"]), F(x["amount"])) for x in evs if x["kind"] == "BONUS"],
            "child": sorted([(parse_date(x["date"]), x["ref"], F(x["amount"])) for x in evs if x["kind"] == "CHILD"]),
            "credit": sorted([[parse_date(x["date"]), x["ref"], F(x["amount"])] for x in evs if x["kind"] == "CREDIT"]),
            "loan": sorted([[parse_date(x["date"]), x["ref"], F(x["amount"]), F(x["rate"])]
                            for x in evs if x["kind"] == "LOAN"]),
            "history": [],  # (period, rate used, weight)
            "started": False,
        }
        state[e["id"]] = st
    lines = []
    total_net = F(0)
    for p in PERIODS:
        for e in emps:
            if not any(employed(e, d) for d in p.days):
                continue
            st = state[e["id"]]
            out = {}
            hourly = e["type"] == "HOURLY"
            rows = [r for r in by_emp_ts.get(e["id"], []) if p.start <= parse_date(r["date"]) <= p.end]
            # rate in force
            rate = e["rate"]
            rz = st["raise"]
            if rz and rz[0] <= p.start and rz[1] <= p.pay:
                rate = rz[2]
            # 1. hours
            reg = ot15 = ot2 = hol = night = F(0)
            if hourly:
                h = {}
                for r in rows:
                    if r["kind"] == "WORK":
                        d = parse_date(r["date"])
                        ph, nh = shift_hours(r["start"], r["end"])
                        h[d] = h.get(d, F(0)) + ph
                        night += nh
                for wk in (p.days[:7], p.days[7:]):
                    a, b, c, dd = classify_week(wk, h)
                    reg += a
                    ot15 += b
                    ot2 += c
                    hol += dd
            # 2. leave used
            S = sum((F(r["hours"]) for r in rows if r["kind"] == "SICK"), F(0))
            V = sum((F(r["hours"]) for r in rows if r["kind"] == "VAC"), F(0))
            U = sum((F(r["hours"]) for r in rows if r["kind"] == "UNPAID"), F(0))
            paid_s = min(S, st["sick"])
            paid_v = min(V, st["vac"])
            st["sick"] -= paid_s
            st["vac"] -= paid_v
            unpaid = U + (S - paid_s) + (V - paid_v)
            # 3. earnings
            earn = {}
            k_hol = sum(1 for d in p.days if d in HOLIDAYS and d.weekday() < 5 and employed(e, d))
            w_days = sum(1 for d in p.working if employed(e, d))
            if hourly:
                earn["REG"] = rnd(reg * rate)
                earn["OT"] = rnd(ot15 * rate * F(3, 2) + ot2 * rate * 2)
                earn["HOL"] = rnd(hol * rate * F(3, 2))
                earn["HOLALLOW"] = rnd(8 * k_hol * rate)
                earn["NIGHT"] = rnd(night * F("1.75"))
                earn["SICK"] = rnd(paid_s * rate)
                earn["VAC"] = rnd(paid_v * rate)
                weight = reg + F(3, 2) * ot15 + 2 * ot2 + F(3, 2) * hol + 8 * k_hol + paid_s + paid_v
            else:
                earn["SALARY"] = rnd(rate * w_days / 260 - rate * unpaid / 2080)
                assert earn["SALARY"] >= 0
                weight = F(w_days, 260) - unpaid / 2080
            st["history"].append((p, rate, weight))
            retro = F(0)
            if rz and rz[1] > P01:
                # is this the retro period Q?
                q = next(x for x in PERIODS if x.pay >= rz[1]) if rz[1] <= PERIODS[-1].pay else None
                if q is p:
                    tot = F(0)
                    for (pp, used, wgt) in st["history"]:
                        if pp.start >= rz[0] and pp.pay < rz[1]:
                            tot += (rz[2] - used) * wgt
                    retro = rnd(tot)
            earn["RETRO"] = retro
            earn["BONUS"] = sum((a for d, a in st["bonus"] if p.start <= d <= p.end), F(0))
            # 4. accrual, caps, payout
            if hourly:
                worked = reg + ot15 + ot2 + hol
                c = worked / 30 * 100
                s_acc = F(c.numerator // c.denominator, 100)
            else:
                s_acc = F("1.85") if all(employed(e, d) for d in p.working) else F(0)
            if employed(e, p.end):
                v_acc = F(4) if (p.end - e["hired"]).days >= 365 else F(3)
            else:
                v_acc = F(0)
            st["sick"] = min(st["sick"] + s_acc, F(48))
            st["vac"] = min(st["vac"] + v_acc, F(160))
            final = e["terminated"] is not None and p.start <= e["terminated"] <= p.end
            payout = F(0)
            if final:
                payout = rnd(st["vac"] * (rate if hourly else rate / 2080))
                st["vac"] = F(0)
            earn["VACPAYOUT"] = payout
            gross = sum(earn.values(), F(0))
            regular = gross - earn["BONUS"]
            pensionable = sum((earn.get(x, F(0)) for x in
                               ("REG", "OT", "HOL", "HOLALLOW", "SICK", "VAC", "SALARY", "RETRO")), F(0))
            # 5. pre-tax
            pension = max(F(0), min(rnd(pensionable * e["pct"] / 100), F(6000) - st["pension_ytd"]))
            er_pension = rnd(pension * F(1, 2))
            due = PREMIUM[e["health"]] + st["arrears"]
            health = min(due, regular - pension)
            st["arrears"] = due - health
            # 6. taxes
            taxable = regular - pension - health
            income = income_tax(taxable, e)
            bonustax = rnd(earn["BONUS"] * F("0.19"))
            cw = gross - health
            W = st["wages_ytd"]
            soc = rnd(F("0.062") * (min(W + cw, 168000) - min(W, 168000)))
            med = rnd(F("0.0145") * cw + F("0.009") * (max(W + cw, 200000) - max(W, 200000)))
            local = rnd(F("0.015") * (taxable + earn["BONUS"])) if e["local"] else F(0)
            # 7. post-tax
            disp = gross - income - bonustax - soc - med - local
            limit = floor_c(disp / 2)
            child_taken = []
            for (d, ref, amt) in st["child"]:
                if d <= p.end:
                    t = min(amt, limit)
                    limit -= t
                    child_taken.append(t)
            child = sum(child_taken, F(0))
            L = max(F(0), min(floor_c(disp / 4), max(F(0), disp - F("435.00"))) - child)
            credit_taken = []
            for o in st["credit"]:
                if o[0] <= p.end and o[2] > 0:
                    t = min(o[2], L)
                    L -= t
                    credit_taken.append([o, t])
            union = min(rnd(F("0.0125") * (earn.get("REG", F(0)) + earn.get("SALARY", F(0)))), F(30)) \
                if e["union"] else F(0)
            loan_taken = []
            for o in st["loan"]:
                if o[0] <= p.end and o[2] > 0:
                    loan_taken.append([o, min(o[3], o[2])])
            def net_now():
                return (gross - pension - health - income - bonustax - soc - med - local
                        - sum((t for t in child_taken), F(0)) - sum((x[1] for x in credit_taken), F(0))
                        - union - sum((x[1] for x in loan_taken), F(0)))
            net = net_now()
            if net < 0:
                short = -net
                for x in reversed(loan_taken):
                    cut = min(x[1], short)
                    x[1] -= cut
                    short -= cut
                cut = min(union, short)
                union -= cut
                short -= cut
                for x in reversed(credit_taken):
                    cut = min(x[1], short)
                    x[1] -= cut
                    short -= cut
                for i in reversed(range(len(child_taken))):
                    cut = min(child_taken[i], short)
                    child_taken[i] -= cut
                    short -= cut
                if short > 0:
                    # last resort: the health premium is cut and carried as arrears; taxes stand
                    assert health >= short
                    health -= short
                    st["arrears"] += short
                    short = F(0)
                net = net_now()
                assert net == 0, net
            for x in credit_taken:
                x[0][2] -= x[1]
            for x in loan_taken:
                x[0][2] -= x[1]
            child = sum(child_taken, F(0))
            credit = sum((x[1] for x in credit_taken), F(0))
            loan = sum((x[1] for x in loan_taken), F(0))
            # 8. ytd
            st["pension_ytd"] += pension
            st["wages_ytd"] += cw
            out.update({"H_REG": reg, "H_OT15": ot15, "H_OT2": ot2, "H_HOL": hol, "H_NIGHT": night})
            out.update(earn)
            out.update({"GROSS": gross, "PENSION": pension, "HEALTH": health, "INCOME": income,
                        "BONUSTAX": bonustax, "SOC": soc, "MED": med, "LOCAL": local, "CHILD": child,
                        "CREDIT": credit, "UNION": union, "LOAN": loan, "NET": net, "ER_PENSION": er_pension,
                        "SICKBAL": st["sick"], "VACBAL": st["vac"]})
            for code in ORDER:
                v = out.get(code, F(0))
                if v != 0 or code in ALWAYS:
                    lines.append(f"{p.name}|{e['id']}|{code}|{fmt2(v)}\n")
            total_net += net
    text = "".join(lines)
    ans = f"{fmt2(total_net)}:{hashlib.sha256(text.encode()).hexdigest()[:16]}"
    return ans, text


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cdir = os.path.join(here, "data", "cases")
    answer = {}
    for name in sorted(os.listdir(cdir)):
        if os.path.isdir(os.path.join(cdir, name)):
            answer[name], _ = run_case(os.path.join(cdir, name))
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
