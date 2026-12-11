#!/usr/bin/env python3
"""Reference solution for li-vendor-payments: reads data/ and prints the answer object as one JSON line."""
import csv
import glob
import json
import os
import re
from datetime import date, datetime, timedelta

import openpyxl

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def P(*a):
    return os.path.join(D, *a)


def clean_iban(s):
    return re.sub(r"\s+", "", s or "").upper()


# ---------------------------------------------------------------- vendor master snapshots (two export formats)
snaps = {}
for fn in sorted(glob.glob(P("erp", "vendor_master", "vendors_*.csv"))):
    txt = open(fn, encoding="utf-8").read()
    delim = ";" if txt.split("\n", 1)[0].count(";") > 2 else ","
    rows = list(csv.DictReader(txt.splitlines(), delimiter=delim))
    month = os.path.basename(fn)[8:15]
    snap = {}
    for r in rows:
        vid = r.get("vendor_id") or r.get("Kreditor")
        snap[vid] = {"name": r.get("name") or r.get("Name"), "iban": clean_iban(r.get("iban") or r.get("IBAN")),
                     "street": r.get("street") or r.get("Strasse"), "plz": r.get("postcode") or r.get("PLZ")}
    snaps[month] = snap
first_month = min(snaps)

# ---------------------------------------------------------------- audit log and transaction log
audit = []
for fn in sorted(glob.glob(P("erp", "audit", "*.jsonl"))):
    for line in open(fn, encoding="utf-8"):
        audit.append(json.loads(line))
stad = []
for fn in sorted(glob.glob(P("erp", "tcode_log", "*.csv"))):
    with open(fn, encoding="utf-8") as f:
        for r in csv.reader(f, delimiter=";"):
            if r[0].startswith("Datum"):
                continue
            stad.append((datetime.strptime(r[0], "%d.%m.%Y %H:%M:%S"), r[1].lower(), r[2], r[3], r[4]))
gap = [a for a in audit if a["action"] == "SYSTEM"]
gap_from = datetime.strptime(gap[0]["ts"], "%Y-%m-%dT%H:%M:%SZ")
gap_to = datetime.strptime(gap[1]["ts"], "%Y-%m-%dT%H:%M:%SZ")

# ---------------------------------------------------------------- tickets: verified bank changes
verified = {}
for fn in sorted(glob.glob(P("tickets", "*.txt"))):
    t = open(fn, encoding="utf-8").read()
    m = re.search(r"Vendor (K\d+) .*?IBAN ([A-Z]{2}[0-9A-Z ]+?)\)\. Callback .*?vendor confirmed", t, re.S)
    if m and "Change approved" in t:
        verified.setdefault(m.group(1), set()).add(clean_iban(m.group(2)))


def legit_ibans(vid):
    first = [snaps[m][vid]["iban"] for m in sorted(snaps) if vid in snaps[m]][0]
    return {first} | verified.get(vid, set())


# ---------------------------------------------------------------- bank statements
debits, credits = [], []
for fn in sorted(glob.glob(P("bank", "statements", "*", "*", "*.sta"))):
    lines = open(fn, encoding="utf-8").read().replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(":61:"):
            m = re.match(r":61:(\d{6})(\d{4})([DC])([\d,]+)N", line)
            vd = datetime.strptime(m.group(1), "%y%m%d").date()
            amt = float(m.group(4).replace(",", "."))
            info = lines[i + 1][4:]
            sub = dict((k, v) for k, v in re.findall(r"\?(\d\d)([^?]*)", info))
            purpose = "".join(sub.get(f"{k}", "") for k in range(21, 30)).replace("SVWZ+", "")
            e = {"vd": vd, "amt": amt, "iban": sub.get("31", ""), "purpose": purpose, "eref": sub.get("20", "")}
            (debits if m.group(3) == "D" else credits).append(e)
pay = []
for e in debits:
    m = re.match(r"(K\d+) (.*)", e["purpose"])
    if m and e["iban"]:
        e["vid"] = m.group(1)
        e["invs"] = m.group(2).split()
        pay.append(e)

# q1-q3: the Halberg payment
hal = [e for e in pay if "HI-2026-0331" in e["invs"]][0]
q1 = hal["iban"]
setter = [a for a in audit if a["vendor"] == hal["vid"] and a["field"] == "IBAN" and a["new"] == q1][0]
q2 = setter["user"]
assets = {r["hostname"]: r["assigned_to"] for r in csv.DictReader(open(P("it", "assets.csv"), encoding="utf-8"))}
rows = list(openpyxl.load_workbook(P("hr", "mitarbeiter.xlsx"), read_only=True).active.iter_rows(values_only=True))
staff = [dict(zip(rows[0], r)) for r in rows[1:]]
by_pid = {s["Personalnr"]: s for s in staff}
by_user = {s["Benutzer"]: s for s in staff}
absn = []
for fn in sorted(glob.glob(P("hr", "abwesenheiten_*.xlsx"))):
    rr = list(openpyxl.load_workbook(fn, read_only=True).active.iter_rows(values_only=True))
    for r in rr[1:]:
        absn.append((r[0], r[1].date() if isinstance(r[1], datetime) else r[1], r[2].date() if isinstance(r[2], datetime) else r[2]))


def absent(user, d):
    pid = by_user[user]["Personalnr"]
    return any(p == pid and a <= d <= b for p, a, b in absn)


set_day = datetime.strptime(setter["ts"], "%Y-%m-%dT%H:%M:%SZ").date()
assert absent(q2, set_day)
insider = by_pid[assets[setter["terminal"]]]
q3 = f"{insider['Vorname']} {insider['Nachname']}"
insider_host = setter["terminal"]

# q4-q8: payments to accounts that are not the vendor's own
div = [e for e in pay if e["iban"] not in legit_ibans(e["vid"])]
returned = [c for c in credits if "RETURN" in c["purpose"]]
ret_refs = {c["eref"] for c in returned}
q4 = sorted({e["vid"] for e in div})
q5 = len(div)
q6 = sorted({e["iban"] for e in div})
q7 = min(e["vd"] for e in div).isoformat()
q8 = round(sum(e["amt"] for e in div) - sum(c["amt"] for c in returned if c["eref"] in {e["eref"] for e in div}), 2)

# q9-q11: the vendor the insider created at his own address
created = [a for a in audit if a["action"] == "CREATE" and a["user"] == insider["Benutzer"]]
last = snaps[max(snaps)]


def norm_street(s):
    return re.sub(r"\s*/.*$", "", s).strip().lower()


cands = [a["vendor"] for a in created if norm_street(last[a["vendor"]]["street"]) == norm_street(insider["Strasse"])
         and last[a["vendor"]]["plz"] == str(insider["PLZ"])]
assert len(cands) == 1, cands
q9 = cands[0]
shell_pay = [e for e in pay if e["vid"] == q9]
q10 = round(sum(e["amt"] for e in shell_pay) - sum(c["amt"] for c in credits if c["eref"] in {e["eref"] for e in shell_pay}), 2)
q11 = sum(len(e["invs"]) for e in shell_pay)

# q12: days on which bank details were changed under an account that is not the terminal owner's
def owner_pid(term):
    return assets.get(term) or None


dates = set()
for a in audit:
    if a["field"] in ("IBAN", "BIC") and owner_pid(a["terminal"]) and owner_pid(a["terminal"]) != by_user[a["user"]]["Personalnr"]:
        dates.add(a["ts"][:10])
for ts, u, term, tc, obj in stad:
    if gap_from <= ts <= gap_to and tc == "FK02" and owner_pid(term) and owner_pid(term) != by_user[u]["Personalnr"]:
        dates.add(ts.date().isoformat())
q12 = sorted(dates)

print(json.dumps({"q1": q1, "q2": q2, "q3": q3, "q4": q4, "q5": q5, "q6": q6, "q7": q7, "q8": q8, "q9": q9,
                  "q10": q10, "q11": q11, "q12": q12}))
