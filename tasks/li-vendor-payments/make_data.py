#!/usr/bin/env python3
"""Write data/ for li-vendor-payments from scratch, next to this file.

Deterministic (fixed seeds, no wall clock). The ground truth comes from the generator's own state and is printed as the
last line (one JSON object); the line before it holds the answers of the main wrong paths.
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
R = random.Random(81273)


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
    fixed = datetime(2026, 7, 6, 9, 0, 0)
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
                data = re.sub(rb"<dcterms:modified([^>]*)>[^<]*<", rb"<dcterms:modified\1>2026-07-06T09:00:00Z<", data)
                data = re.sub(rb"<dcterms:created([^>]*)>[^<]*<", rb"<dcterms:created\1>2026-07-06T09:00:00Z<", data)
            info = zipfile.ZipInfo(name, date_time=(2026, 7, 6, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    write_bytes(path, out.getvalue())


def csv_text(header, rows, delim=","):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delim)
    w.writerow(header)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def days(a, b):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


START, END = date(2025, 1, 1), date(2026, 6, 30)
HOLI = {date(2025, 1, 1), date(2025, 4, 18), date(2025, 4, 21), date(2025, 5, 1), date(2025, 5, 29), date(2025, 6, 9),
        date(2025, 10, 3), date(2025, 10, 31), date(2025, 12, 25), date(2025, 12, 26), date(2026, 1, 1),
        date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 1), date(2026, 5, 14), date(2026, 5, 25)}
BDAYS = [d for d in days(START, END) if d.weekday() < 5 and d not in HOLI]
BDSET = set(BDAYS)


def next_bday(d, n=1):
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in HOLI:
            n -= 1
    return d


def month_end(y, m):
    return (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))


MONTHS = [(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 7)]
AUDIT_GAP = (datetime(2025, 9, 3, 6, 12, 0), datetime(2025, 10, 2, 14, 40, 0))
SNAP_SWITCH = (2025, 11)


# ----------------------------------------------------------------------------------------------------------------
# IBANs with valid check digits
# ----------------------------------------------------------------------------------------------------------------
def iban(cc, bban):
    num = "".join(str(int(ch, 36)) for ch in (bban + cc + "00"))
    chk = 98 - int(num) % 97
    return f"{cc}{chk:02d}{bban}"


def digits(n, rng=R):
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


BANKS_DE = [("20040060", "COBADEFFXXX"), ("50010517", "INGDDEFFXXX"), ("20050550", "HASPDEHHXXX"),
            ("10010010", "PBNKDEFFXXX"), ("70020270", "HYVEDEMMXXX"), ("37040044", "COBADEFFXXX"),
            ("20070000", "DEUTDEHHXXX"), ("21050170", "NOLADE21KIE")]


def de_iban(rng=R):
    blz, bic = rng.choice(BANKS_DE)
    return iban("DE", blz + digits(10, rng)), bic


def fmt_iban(s):
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


# ----------------------------------------------------------------------------------------------------------------
# People
# ----------------------------------------------------------------------------------------------------------------
STREETS = ["Wandsbeker Chaussee", "Eppendorfer Weg", "Bramfelder Strasse", "Osterstrasse", "Lange Reihe",
           "Hoheluftchaussee", "Fuhlsbuettler Strasse", "Elbchaussee", "Billstedter Hauptstrasse", "Max-Brauer-Allee",
           "Rahlstedter Strasse", "Harburger Ring", "Schanzenstrasse", "Muehlenkamp", "Grindelallee"]
PLZ = ["22089", "20249", "22305", "20259", "20099", "20251", "22307", "22763", "22117", "22765", "22149", "21073",
       "20357", "22303", "20146"]
FN = ["Anna", "Ben", "Clara", "David", "Eva", "Felix", "Greta", "Hannes", "Ida", "Jonas", "Katrin", "Lukas", "Mia",
      "Niklas", "Olga", "Paul", "Ronja", "Sven", "Tina", "Uwe", "Vera", "Wolfgang", "Yvonne", "Jan", "Lena", "Kai",
      "Nora", "Ole", "Pia", "Rolf"]
LN = ["Albers", "Becker", "Claussen", "Dittmer", "Ehlers", "Fischer", "Gerdes", "Hansen", "Jensen", "Koch", "Lorenzen",
      "Martens", "Nissen", "Ohlsen", "Petersen", "Quast", "Rasmussen", "Schulz", "Thiessen", "Ulrich", "Voss", "Wulf",
      "Zander", "Busch", "Krause", "Lange", "Meyer", "Schmidt", "Wagner", "Peters"]
employees = []


def emp(first, last, user, dept, role, host, fixed_addr=None):
    i = len(employees)
    if fixed_addr:
        st, nr, plz = fixed_addr
    else:
        k = R.randrange(len(STREETS))
        st, nr, plz = STREETS[k], str(R.randint(2, 240)), PLZ[k]
    e = {"id": f"P{4100 + i * 3}", "first": first, "last": last, "name": f"{first} {last}", "user": user,
         "dept": dept, "role": role, "host": host, "street": f"{st} {nr}", "plz": plz, "city": "Hamburg"}
    employees.append(e)
    return e


TB = emp("Torsten", "Brenner", "tbrenner", "Finance", "Accounts payable clerk", "KGF-WS-0217",
         ("Wandsbeker Chaussee", "112", "22089"))
MH = emp("Monika", "Hartl", "mhartl", "Finance", "Accounts payable clerk", "KGF-WS-0221")
JW = emp("Jana", "Weber", "jweber", "Finance", "Accounts payable clerk", "KGF-WS-0230")
SK = emp("Sabine", "Kroll", "skroll", "Finance", "AP team lead", "KGF-WS-0204", ("Osterstrasse", "57", "20259"))
FV = emp("Frank", "Vogel", "fvogel", "Finance", "CFO", "KGF-NB-0102")
LM = emp("Lars", "Meier", "lmeier", "Finance", "Treasury", "KGF-WS-0212")
AN = emp("Anke", "Neumann", "aneumann", "Finance", "General ledger accountant", "KGF-WS-0208")
FIN = [TB, MH, JW, SK, FV, LM, AN]
used_users = {e["user"] for e in employees}
for dept, n in (("Operations", 22), ("Sales", 9), ("IT", 6), ("HR", 3), ("Fleet", 10)):
    for _ in range(n):
        while True:
            f, l = R.choice(FN), R.choice(LN)
            u = (f[0] + l).lower()
            if u not in used_users:
                break
        used_users.add(u)
        emp(f, l, u, dept, R.choice(["Coordinator", "Dispatcher", "Manager", "Specialist", "Driver lead"]),
            f"KGF-{R.choice(['WS', 'NB'])}-{R.randint(300, 899):04d}")

# absences
absences = []  # emp id, from, to, type


def absent(e, a, b, typ):
    absences.append((e["id"], a, b, typ))


for e in employees:
    for y in (2025, 2026):
        for _ in range(R.randint(2, 4)):
            a = date(y, R.randint(1, 12 if y == 2025 else 6), R.randint(1, 20))
            if a > END:
                continue
            absent(e, a, a + timedelta(days=R.randint(2, 11)), R.choice(["Urlaub", "Urlaub", "Urlaub", "Krank", "Fortbildung"]))
# leave that matters (set explicitly, the random ones for these three are replaced)
absences = [a for a in absences if a[0] not in (MH["id"], JW["id"], TB["id"])]
for a, b, typ in ((date(2025, 3, 17), date(2025, 3, 21), "Urlaub"), (date(2025, 7, 28), date(2025, 8, 8), "Urlaub"),
                  (date(2025, 9, 8), date(2025, 9, 19), "Urlaub"), (date(2025, 11, 3), date(2025, 11, 7), "Urlaub"),
                  (date(2025, 12, 8), date(2025, 12, 12), "Fortbildung"), (date(2026, 2, 16), date(2026, 2, 20), "Krank"),
                  (date(2026, 4, 27), date(2026, 5, 8), "Urlaub")):
    absent(MH, a, b, typ)
for a, b, typ in ((date(2025, 5, 12), date(2025, 5, 23), "Urlaub"), (date(2026, 1, 19), date(2026, 1, 23), "Krank"),
                  (date(2026, 3, 23), date(2026, 3, 27), "Krank"), (date(2025, 8, 18), date(2025, 8, 29), "Urlaub")):
    absent(JW, a, b, typ)
for a, b, typ in ((date(2025, 6, 23), date(2025, 7, 4), "Urlaub"), (date(2025, 12, 22), date(2026, 1, 2), "Urlaub"),
                  (date(2026, 6, 15), date(2026, 6, 26), "Urlaub")):
    absent(TB, a, b, typ)


def is_absent(e, d):
    return any(x[0] == e["id"] and x[1] <= d <= x[2] for x in absences)


# ----------------------------------------------------------------------------------------------------------------
# Vendors
# ----------------------------------------------------------------------------------------------------------------
VNAMES = ["Brandt Hafenlogistik GmbH", "Ostsee Kuehltransporte KG", "Thamesgate Container Services Ltd",
          "Elbtal Reifenservice GmbH", "Wendt Spedition GmbH & Co. KG", "Halberg Industrietechnik GmbH",
          "Nordhafen Stevedoring GmbH", "Kroll Catering & Events", "Hanse Diesel Vertrieb GmbH", "Marquardt IT-Systeme",
          "Lueders Gebaeudereinigung", "Kranservice Petersen", "Bauer Telematik GmbH", "Fehmarn Fuehrungskraefte",
          "Containerdepot Waltershof", "Schiffsausruestung Ahrens", "Dansk Faergelogistik ApS", "Polski Transport Sp. z o.o.",
          "Rhein-Ruhr Leasing AG", "Versicherungskontor Holsten", "Tankstellenbetrieb Moorfleet", "Paletten Krause",
          "Druckerei am Hafen", "Kanzlei Dr. Albers", "Energiehandel Nord", "Werkstatt Billbrook", "Zollagentur Hamann",
          "Kuehlhaus Altenwerder", "Reifen Union Nord", "Schulungszentrum Logistik", "Bueroversand Lange",
          "Sicherheitsdienst Hanse", "Gruenpflege Ohlsdorf", "Fahrzeugbau Schmidt", "Lagertechnik Voss",
          "Arbeitsschutz Wulf", "Mobilfunk Partner Nord", "Kurierdienst Elbe", "Rechenzentrum Harburg",
          "Hafenfaehren Service", "Transportversicherung Nissen", "Mautservice Europa", "Planen und Gurte Busch",
          "Ladungssicherung Meyer", "Abfallwirtschaft Stellingen", "Northumbria Haulage Ltd"]
vendors = []
for i, nm in enumerate(VNAMES):
    vid = f"K{70010 + i * 3}"
    cur = "EUR"
    if nm.endswith("Ltd"):
        cc, cur = "GB", "GBP"
        ib = iban("GB", "".join(R.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(4)) + digits(14))
        bic = "BARCGB22XXX"
        city, plz, street = R.choice(["London", "Felixstowe", "Newcastle"]), f"{R.choice(['IP11', 'E14', 'NE1'])} {R.randint(1, 9)}AB", f"{R.randint(1, 90)} Dock Road"
        vat = f"GB{digits(9)}"
    elif "ApS" in nm:
        cc, cur = "DK", "DKK"
        ib, bic = iban("DK", digits(14)), "DABADKKKXXX"
        city, plz, street, vat = "Esbjerg", "6700", f"Havnegade {R.randint(1, 60)}", f"DK{digits(8)}"
    elif "Sp. z o.o." in nm:
        cc = "PL"
        ib, bic = iban("PL", digits(24)), "PKOPPLPWXXX"
        city, plz, street, vat = "Szczecin", "70-001", f"ul. Portowa {R.randint(1, 60)}", f"PL{digits(10)}"
    else:
        cc = "DE"
        ib, bic = de_iban()
        k = R.randrange(len(STREETS))
        city, plz, street = "Hamburg", PLZ[k], f"{STREETS[k]} {R.randint(1, 300)}"
        vat = f"DE{digits(9)}"
    vendors.append({"id": vid, "name": nm, "cc": cc, "cur": cur, "iban": ib, "bic": bic, "city": city, "plz": plz,
                    "street": street, "vat": vat, "created": date(2016 + R.randint(0, 8), R.randint(1, 12), R.randint(1, 28)),
                    "status": "active"})
V = {v["name"]: v for v in vendors}
BRANDT, OSTSEE, THAMES, ELBTAL, WENDT, HALBERG = (V[n] for n in VNAMES[:6])
NORDHAFEN, KROLLCAT = V["Nordhafen Stevedoring GmbH"], V["Kroll Catering & Events"]
KROLLCAT["street"], KROLLCAT["plz"], KROLLCAT["city"] = "Osterstrasse 57", "20259", "Hamburg"
SHELL = {"id": "K70151", "name": "Lindqvist Logistikberatung", "cc": "DE", "cur": "EUR",
         "iban": iban("DE", "43060967" + digits(10)), "bic": "GENODEM1GLS", "city": "Hamburg", "plz": "22089",
         "street": "Wandsbeker Chaussee 112 / Hinterhaus", "vat": f"DE{digits(9)}", "created": date(2025, 3, 11),
         "status": "active"}
SHELL["_by"] = TB
vendors.append(SHELL)
NEWV = [SHELL]
for vid, nm, cr, by in (("K70148", "Moorburg Elektrotechnik GmbH", date(2025, 2, 18), MH),
                        ("K70154", "Altona Druckluft Service", date(2025, 6, 3), TB),
                        ("K70157", "Stader Hafenreinigung GmbH", date(2025, 10, 21), JW),
                        ("K70160", "Wilhelmsburg Gabelstapler KG", date(2026, 2, 3), TB)):
    ib, bic = de_iban()
    k = R.randrange(len(STREETS))
    nv = {"id": vid, "name": nm, "cc": "DE", "cur": "EUR", "iban": ib, "bic": bic, "city": "Hamburg", "plz": PLZ[k],
          "street": f"{STREETS[k]} {R.randint(1, 300)}", "vat": f"DE{digits(9)}", "created": cr, "status": "active",
          "_by": by}
    vendors.append(nv)
    NEWV.append(nv)
VID = {v["id"]: v for v in vendors}

# The mule accounts are at bank codes no bank holds (German and Lithuanian codes never begin with 0; the
# Dutch one is invented), with test BICs (a location code ending in 0), so no real account is named.
MULES = [("DE", iban("DE", "00011001" + digits(10)), "QDBKDEB0XXX", "Kurt Wenzel"),
         ("LT", iban("LT", "00025" + digits(11)), "QRVBLT20XXX", "Daria Sokol"),
         ("NL", iban("NL", "QMBK" + digits(10)), "QMBKNL20XXX", "M. de Ruiter")]

# ----------------------------------------------------------------------------------------------------------------
# Vendor master state over time: list of (ts, vendor, field, old, new, user, terminal, kind)
# ----------------------------------------------------------------------------------------------------------------
changes = []


def chg(ts, v, field, new, user, term, kind):
    old = v[field]
    changes.append({"ts": ts, "vid": v["id"], "field": field, "old": old, "new": new, "user": user, "term": term,
                    "kind": kind})
    v[field] = new


# state replay needs initial values; keep a copy
initial = {v["id"]: dict(v) for v in vendors}

# legitimate bank changes (with verification tickets), and plain address changes
LEGIT = []
legit_plan = [("Hanse Diesel Vertrieb GmbH", date(2025, 4, 14), MH), ("Bauer Telematik GmbH", date(2025, 8, 26), SK),
              ("Kuehlhaus Altenwerder", date(2026, 1, 13), MH), ("Containerdepot Waltershof", date(2026, 3, 10), JW),
              ("Dansk Faergelogistik ApS", date(2025, 10, 21), SK)]
# ----------------------------------------------------------------------------------------------------------------
# Fraud plan
# ----------------------------------------------------------------------------------------------------------------
# (vendor, set date, revert date or None, mule index, account used, invoice amount, invoice no)
FRAUD = [
    (BRANDT, date(2025, 9, 15), date(2025, 9, 18), 0, MH, 36480.00, "BHL-2025-0811"),
    (OSTSEE, date(2025, 11, 3), date(2025, 11, 6), 0, MH, 22915.40, "OKT-25-1093"),
    (THAMES, date(2025, 12, 8), date(2025, 12, 11), 1, MH, 18400.00, "TCS-INV-77120"),
    (ELBTAL, date(2026, 1, 19), date(2026, 1, 22), 1, JW, 12960.00, "ERS-2026-0112"),
    (BRANDT, date(2026, 2, 16), date(2026, 2, 19), 2, MH, 41200.00, "BHL-2026-0129"),
    (WENDT, date(2026, 3, 24), date(2026, 5, 4), 2, JW, 27350.00, "WS-2026-03-118"),
    (HALBERG, date(2026, 4, 27), date(2026, 4, 30), 2, MH, 48210.00, "HI-2026-0331"),
]
RETURNED = {"ERS-2026-0112"}
DUP_RUN_FRAUD = "OKT-25-1093"  # the payment-run file holding this payment was submitted twice; the bank refused the copy

# ----------------------------------------------------------------------------------------------------------------
# Invoices
# ----------------------------------------------------------------------------------------------------------------
invoices = []
inv_seq = [5100000]


def add_inv(v, d, amount, inv_no, entered, appr, terms=30, status="posted", tag=None):
    inv_seq[0] += R.randint(1, 4)
    inv = {"doc": f"51{inv_seq[0]}", "vid": v["id"], "no": inv_no, "date": d, "post": next_bday(d, R.randint(1, 4)),
           "amount": round(amount, 2), "cur": v["cur"], "due": d + timedelta(days=terms), "entered": entered,
           "appr": appr, "status": status, "tag": tag}
    invoices.append(inv)
    return inv


def approvers(amount_eur, d):
    if amount_eur >= 5000:
        return [SK["user"], FV["user"]]
    return [SK["user"]]


FX = {}  # (date, cur) -> units per EUR
rate = {"GBP": 0.845, "DKK": 7.459, "USD": 1.085, "CHF": 0.948, "PLN": 4.29}
for d in days(START - timedelta(days=5), END):
    for c in rate:
        if c == "DKK":
            rate[c] = round(7.459 + R.uniform(-0.003, 0.003), 4)
        else:
            rate[c] = round(rate[c] * (1 + R.gauss(0, 0.003)), 4)
        FX[(d, c)] = rate[c]


def fx_on(d, c):
    while (d, c) not in FX:
        d -= timedelta(days=1)
    return FX[(d, c)]


fraud_inv = {}
for v in vendors:
    if v is SHELL:
        continue
    freq = R.choice([14, 21, 30, 30, 45, 60])
    if v in (BRANDT, OSTSEE, THAMES, ELBTAL, WENDT, HALBERG):
        freq = R.choice([30, 45])
    size = R.choice([800, 2500, 6000, 15000, 30000])
    d = max(START, v["created"]) + timedelta(days=R.randint(0, freq))
    k = 0
    pref = "".join(w[0] for w in v["name"].split()[:3]).upper()
    while d <= END - timedelta(days=5):
        k += 1
        amt = size * R.uniform(0.6, 1.4)
        if v["cur"] == "DKK":
            amt *= 7.46
        add_inv(v, d, amt, f"{pref}-{d:%y}-{k:04d}", R.choice([TB, MH, JW])["user"], approvers(amt, d))
        d += timedelta(days=freq + R.randint(-5, 5))
# the invoices behind the diversions; the vendors have no other invoice due near them
def next_run_after(d):
    d += timedelta(days=1)
    while not (d in BDSET and d.weekday() in (1, 4)):
        d += timedelta(days=1)
    return d


for v, sd, rd, mi, acct, amt, no in FRAUD:
    r2 = next_run_after(sd)
    assert r2 < rd, (no, r2, rd)
    due = next_bday(r2, 2)
    invoices[:] = [i for i in invoices if not (i["vid"] == v["id"] and abs((i["due"] - due).days) <= 12)]
    if v is WENDT:
        invoices[:] = [i for i in invoices if not (i["vid"] == v["id"] and date(2026, 3, 10) <= i["due"] <= date(2026, 5, 15))]
    d = due - timedelta(days=30)
    fraud_inv[no] = add_inv(v, d, amt, no, R.choice([TB, MH, JW])["user"], approvers(amt if v["cur"] == "EUR" else amt / 0.85, d))
# the shell vendor: invoices just under the second-approval threshold, entered by Brenner, approved by Kroll alone
shell_dates = [date(2025, 4, 8), date(2025, 5, 13), date(2025, 6, 10), date(2025, 7, 15), date(2025, 8, 12),
               date(2025, 9, 9), date(2025, 10, 14), date(2025, 11, 11), date(2025, 12, 9), date(2026, 1, 13),
               date(2026, 2, 10), date(2026, 3, 10), date(2026, 4, 14), date(2026, 5, 12), date(2026, 6, 2),
               date(2026, 6, 16)]
shell_inv = []
for i, d in enumerate(shell_dates):
    amt = round(R.uniform(4610, 4995), 2)
    inv = add_inv(SHELL, d, amt, f"LLB-{d:%Y}-{i + 1:03d}", TB["user"], [SK["user"]], terms=21 if d.month < 6 or d.year < 2026 else 30)
    shell_inv.append(inv)
invoices.sort(key=lambda x: (x["date"], x["doc"]))

# ----------------------------------------------------------------------------------------------------------------
# Day by day: vendor master changes, payment runs (Tue and Fri), bank execution next business day
# ----------------------------------------------------------------------------------------------------------------
TERM = {e["user"]: e["host"] for e in employees}
fraud_by_set = {f[1]: f for f in FRAUD}
fraud_by_rev = {f[2]: f for f in FRAUD}
legit_by_date = {d: (n, who) for n, d, who in legit_plan}
runs = []
paid = set()
tcodes = []  # ts, user, terminal, tcode, object
bank = []  # (value date, dict)
run_no = {}
fraud_payments = []
shell_payments = []
ADDR_CHANGES = []
for d in days(START, END):
    if d not in BDSET:
        continue
    # address changes now and then (legit, by whoever is in)
    if R.random() < 0.04:
        v = R.choice([x for x in vendors if x is not SHELL and x["cc"] == "DE" and x is not KROLLCAT and x["created"] < d
                      and x not in (BRANDT, OSTSEE, ELBTAL, WENDT, HALBERG)])
        who = R.choice([e for e in (MH, JW, TB, SK) if not is_absent(e, d)])
        k = R.randrange(len(STREETS))
        ts = datetime(d.year, d.month, d.day, R.randint(8, 16), R.randint(0, 59), R.randint(0, 59))
        chg(ts, v, "street", f"{STREETS[k]} {R.randint(1, 300)}", who["user"], TERM[who["user"]], "address")
        chg(ts + timedelta(seconds=4), v, "plz", PLZ[k], who["user"], TERM[who["user"]], "address")
    if d in legit_by_date:
        n, who = legit_by_date[d]
        v = V[n]
        ts = datetime(d.year, d.month, d.day, 10, R.randint(0, 59), R.randint(0, 59))
        if v["cc"] == "DE":
            nib, nbic = de_iban()
        else:
            nib, nbic = iban("DK", digits(14)), "NDEADKKKXXX"
        chg(ts, v, "iban", nib, who["user"], TERM[who["user"]], "legit")
        chg(ts + timedelta(seconds=3), v, "bic", nbic, who["user"], TERM[who["user"]], "legit")
        LEGIT.append((v["id"], d, who["user"], nib))
    for nv in NEWV:
        if d == nv["created"]:
            ts = datetime(d.year, d.month, d.day, R.randint(8, 15), R.randint(0, 59), R.randint(0, 59))
            changes.append({"ts": ts, "vid": nv["id"], "field": "*", "old": "", "new": "CREATE", "user": nv["_by"]["user"],
                            "term": nv["_by"]["host"], "kind": "create"})
    if d in fraud_by_set:
        v, sd, rd, mi, acct, amt, no = fraud_by_set[d]
        assert is_absent(acct, d), (acct["user"], d)
        ts = datetime(d.year, d.month, d.day, R.choice([7, 17, 18]), R.randint(0, 59), R.randint(0, 59))
        v["_orig"] = (v["iban"], v["bic"])
        chg(ts, v, "iban", MULES[mi][1], acct["user"], TB["host"], "fraud-set")
        chg(ts + timedelta(seconds=5), v, "bic", MULES[mi][2], acct["user"], TB["host"], "fraud-set")
    if d in fraud_by_rev:
        v, sd, rd, mi, acct, amt, no = fraud_by_rev[d]
        assert is_absent(acct, d) or v is WENDT, (acct["user"], d)
        user = acct if is_absent(acct, d) else (MH if is_absent(MH, d) else acct)
        ts = datetime(d.year, d.month, d.day, R.choice([7, 17, 18]), R.randint(0, 59), R.randint(0, 59))
        chg(ts, v, "iban", v["_orig"][0], user["user"], TB["host"], "fraud-revert")
        chg(ts + timedelta(seconds=6), v, "bic", v["_orig"][1], user["user"], TB["host"], "fraud-revert")
    # payment run on Tuesday and Friday
    if d.weekday() in (1, 4) and next_bday(d) <= END:
        due = [i for i in invoices if i["post"] <= d and i["due"] <= next_bday(d, 3) and i["doc"] not in paid
               and i["status"] == "posted" and i["date"] < date(2026, 6, 20)]
        if due:
            n = run_no.get(d, 0) + 1
            run_no[d] = n
            rid = f"{d:%Y%m%d}-{n:02d}"
            pays = {}
            for i in due:
                pays.setdefault(i["vid"], []).append(i)
                paid.add(i["doc"])
            lines = []
            for vid, invs in sorted(pays.items()):
                v = VID[vid]
                amt = round(sum(i["amount"] for i in invs), 2)
                lines.append({"vid": vid, "name": v["name"], "iban": v["iban"], "bic": v["bic"], "amount": amt,
                              "cur": v["cur"], "invs": [i["no"] for i in invs]})
            run = {"id": rid, "date": d, "lines": lines, "msgid": f"KGF{d:%Y%m%d}{n:02d}{R.randint(1000, 9999)}"}
            runs.append(run)
            ts = datetime(d.year, d.month, d.day, 11, R.randint(0, 30), R.randint(0, 59))
            tcodes.append((ts, LM["user"], LM["host"], "F110", rid))
            vd = next_bday(d)
            for k, ln in enumerate(lines):
                eref = f"PR{rid}-{k + 1:04d}"
                ln["eref"] = eref
                eur = ln["amount"] if ln["cur"] == "EUR" else round(ln["amount"] / fx_on(d, ln["cur"]) * 1.0015, 2)
                ln["eur"] = eur
                bank.append((vd, {"dc": "D", "amount": eur, "eref": eref, "text": "SEPA-UEBERWEISUNG" if ln["cur"] == "EUR" else "AUSLANDSZAHLUNG",
                                  "purpose": f"{ln['vid']} {' '.join(ln['invs'])}", "bic": ln["bic"], "iban": ln["iban"],
                                  "name": ln["name"].upper()[:27], "code": "116" if ln["cur"] == "EUR" else "206"}))
                if any(no in ln["invs"] for no in fraud_inv):
                    no = next(no for no in fraud_inv if no in ln["invs"])
                    assert ln["iban"] in [m[1] for m in MULES], (no, ln["iban"])
                    fraud_payments.append({"no": no, "vid": ln["vid"], "iban": ln["iban"], "eur": eur, "vd": vd,
                                           "run": rid, "amount": ln["amount"], "cur": ln["cur"]})
                    if no in RETURNED:
                        rd_ = next_bday(vd, 3)
                        bank.append((rd_, {"dc": "C", "amount": eur, "eref": eref, "text": "SEPA-RUECKUEBERWEISUNG",
                                           "purpose": f"RETURN AC04 KONTO AUFGELOEST ORIG {ln['vid']} {no}",
                                           "bic": ln["bic"], "iban": ln["iban"], "name": ln["name"].upper()[:27],
                                           "code": "159"}))
                        fraud_payments[-1]["returned"] = rd_
                if ln["vid"] == SHELL["id"]:
                    shell_payments.append({"eur": eur, "vd": vd, "invs": list(ln["invs"])})
                for i in ln["invs"]:
                    assert ln["iban"] not in [m[1] for m in MULES] or i in fraud_inv, (i, ln["vid"])
# every diverted invoice was paid to a mule
assert len(fraud_payments) == len(FRAUD), [f["no"] for f in fraud_payments]

# ERP transaction log: every master change, plus background work
for c in changes:
    tc = {"create": "FK01"}.get(c["kind"], "FK02")
    tcodes.append((c["ts"] - timedelta(seconds=R.randint(20, 90)), c["user"], c["term"], tc, c["vid"]))
for d in BDAYS:
    for e in (TB, MH, JW, SK, AN, LM, FV):
        if is_absent(e, d):
            continue
        for _ in range(R.randint(3, 9) if e in (TB, MH, JW) else R.randint(1, 4)):
            ts = datetime(d.year, d.month, d.day, R.randint(8, 16), R.randint(0, 59), R.randint(0, 59))
            tc = R.choice(["MIRO", "MIRO", "FB60", "FK03", "FBL1N", "XK03", "FB03"] if e in (TB, MH, JW, SK)
                          else ["FB50", "FBL3N", "F110", "FAGLL03", "FS10N"])
            obj = R.choice(vendors)["id"] if tc in ("FK03", "XK03", "FBL1N") else (R.choice(invoices)["doc"] if tc in ("MIRO", "FB60", "FB03") else "-")
            tcodes.append((ts, e["user"], e["host"], tc, obj))
# invoice entry by the person recorded on the invoice (a MIRO line on the posting day)
for i in invoices:
    ts = datetime(i["post"].year, i["post"].month, i["post"].day, R.randint(8, 16), R.randint(0, 59), R.randint(0, 59))
    if i["post"] in BDSET:
        tcodes.append((ts, i["entered"], TERM[i["entered"]], "MIRO", i["doc"]))
tcodes.sort(key=lambda x: (x[0], x[1]))

# ----------------------------------------------------------------------------------------------------------------
# Snapshots of the vendor master at month end, replaying changes
# ----------------------------------------------------------------------------------------------------------------
def state_at(ts):
    st = {vid: dict(v) for vid, v in initial.items()}
    for c in changes:
        if c["ts"] > ts:
            break
        if c["kind"] == "create":
            continue
        st[c["vid"]][c["field"]] = c["new"]
    return {vid: s for vid, s in st.items() if s["created"] <= ts.date()}


changes.sort(key=lambda c: c["ts"])
if os.path.isdir(OUT):
    shutil.rmtree(OUT)
snap_ibans = {}
for y, m in MONTHS:
    me = month_end(y, m)
    st = state_at(datetime(me.year, me.month, me.day, 23, 59, 59))
    for vid, s in st.items():
        snap_ibans.setdefault(vid, set()).add(s["iban"])
    rows = []
    for vid in sorted(st):
        s = st[vid]
        if (y, m) < SNAP_SWITCH:
            rows.append([vid, s["name"], s["vat"], s["street"], s["plz"], s["city"], s["cc"], s["iban"], s["bic"],
                         s["cur"], s["status"], s["created"].isoformat()])
        else:
            rows.append([vid, s["name"], s["vat"], s["street"], s["plz"], s["city"], s["cc"], fmt_iban(s["iban"]),
                         s["bic"], s["cur"], s["status"].replace("active", "aktiv"), s["created"].strftime("%d.%m.%Y")])
    if (y, m) < SNAP_SWITCH:
        txt = csv_text(["vendor_id", "name", "vat_id", "street", "postcode", "city", "country", "iban", "bic",
                        "currency", "status", "created"], rows)
    else:
        txt = csv_text(["Kreditor", "Name", "USt-IdNr", "Strasse", "PLZ", "Ort", "Land", "IBAN", "BIC", "Waehrung",
                        "Status", "Angelegt"], rows, delim=";")
    write(f"erp/vendor_master/vendors_{y}-{m:02d}.csv", txt)

# audit log (field level), missing the gap
audit_rows = {}
for c in changes:
    if AUDIT_GAP[0] <= c["ts"] <= AUDIT_GAP[1]:
        continue
    k = c["ts"].strftime("%Y-%m")
    rec = {"ts": c["ts"].strftime("%Y-%m-%dT%H:%M:%SZ"), "user": c["user"], "terminal": c["term"], "object": "LFA1/LFBK",
           "vendor": c["vid"], "field": c["field"].upper() if c["field"] != "*" else "*", "old": c["old"], "new": c["new"],
           "action": "CREATE" if c["kind"] == "create" else "UPDATE"}
    if c["kind"] == "create":
        nv = VID[c["vid"]]
        rec.update({"old": "", "new": f"{nv['name']}; {nv['street']}; {nv['plz']} {nv['city']}; {nv['iban']}"})
    audit_rows.setdefault(k, []).append(rec)
audit_rows.setdefault("2025-09", []).append({"ts": AUDIT_GAP[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "user": "SYSTEM",
                                              "terminal": "-", "object": "AUDIT", "vendor": "-", "field": "-",
                                              "old": "", "new": "change logging suspended: table CDHDR_EXT full", "action": "SYSTEM"})
audit_rows.setdefault("2025-10", []).insert(0, {"ts": AUDIT_GAP[1].strftime("%Y-%m-%dT%H:%M:%SZ"), "user": "SYSTEM",
                                                 "terminal": "-", "object": "AUDIT", "vendor": "-", "field": "-", "old": "",
                                                 "new": "change logging resumed", "action": "SYSTEM"})
for y, m in MONTHS:
    k = f"{y}-{m:02d}"
    rows = sorted(audit_rows.get(k, []), key=lambda r: r["ts"])
    write(f"erp/audit/vendor_changes_{k}.jsonl", "".join(json.dumps(r) + "\n" for r in rows))

# transaction log, monthly
by = {}
for ts, u, term, tc, obj in tcodes:
    by.setdefault(ts.strftime("%Y-%m"), []).append([ts.strftime("%d.%m.%Y %H:%M:%S"), u.upper(), term, tc, obj])
for k in sorted(by):
    write(f"erp/tcode_log/STAD_{k}.csv", csv_text(["Datum/Zeit (UTC)", "Benutzer", "Terminal", "Transaktion", "Objekt"],
                                                  by[k], delim=";"))

# ----------------------------------------------------------------------------------------------------------------
# Payment run files (fixed width) and bank statements (MT940)
# ----------------------------------------------------------------------------------------------------------------
COMPANY_IBAN = iban("DE", "20040060" + "0123456789")
dup_run = None


def runfile(run):
    out = [f"A{'KESSGROVE FREIGHT GMBH':<35}{COMPANY_IBAN:<34}{'COBADEFFXXX':<11}{run['id']:<20}{run['date']:%Y%m%d}{run['msgid']:<35}"]
    tot = 0
    for ln in run["lines"]:
        minor = round(ln["amount"] * 100)
        tot += minor
        rem = ("/INV/" + " ".join(ln["invs"]))[:140]
        out.append(f"C{ln['vid']:<10}{ln['name'][:35]:<35}{ln['iban']:<34}{ln['bic']:<11}{minor:015d}{ln['cur']}{rem:<140}")
    out.append(f"E{len(run['lines']):07d}{tot:018d}")
    return "\n".join(out) + "\n"


for run in runs:
    write(f"ap/payment_runs/{run['date']:%Y}/PAYRUN_{run['id']}.txt", runfile(run))
    if any(DUP_RUN_FRAUD in ln["invs"] for ln in run["lines"]):
        dup_run = run
        write(f"ap/payment_runs/{run['date']:%Y}/PAYRUN_{run['id']}_resend.txt", runfile(run))
write("ap/payment_runs/FORMAT.md", """# Payment run file (bank upload), fixed width, one record per line

Record A (header)
| pos | len | field |
|---|---|---|
| 1 | 1 | record type `A` |
| 2 | 35 | ordering company |
| 37 | 34 | ordering account IBAN |
| 71 | 11 | ordering bank BIC |
| 82 | 20 | payment run id |
| 102 | 8 | execution date YYYYMMDD |
| 110 | 35 | message id (unique per file submitted to the bank) |

Record C (one payment)
| pos | len | field |
|---|---|---|
| 1 | 1 | record type `C` |
| 2 | 10 | vendor id |
| 12 | 35 | beneficiary name |
| 47 | 34 | beneficiary IBAN |
| 81 | 11 | beneficiary BIC |
| 92 | 15 | amount in minor units of the currency, zero padded |
| 107 | 3 | currency |
| 110 | 140 | remittance information |

Record E (trailer): `E`, number of C records (7), sum of the amount fields (18).

The bank executes each accepted file on the next business day and debits the EUR account; payments in other
currencies are converted by the bank.
""")
write(f"bank/messages/{next_bday(dup_run['date']):%Y-%m-%d}_upload_report.txt",
      f"Commerzbank Firmenkunden - Upload report\n\nFile: PAYRUN_{dup_run['id']}.txt  message id {dup_run['msgid']}  "
      f"status: ACCEPTED, {len(dup_run['lines'])} payments\nFile: PAYRUN_{dup_run['id']}_resend.txt  message id "
      f"{dup_run['msgid']}  status: REJECTED (duplicate message id, already processed)\n")

# customer receipts and other bookings
CUSTS = ["Hanseatic Retail Logistics", "Nordwind Moebel AG", "Baltic Paper Trading", "Alster Food Import",
         "Elbe Chemie Handel", "Speicherstadt Kaffee GmbH", "Lueneburg Baustoffe", "Kiel Marine Supplies",
         "Holsten Getraenke Vertrieb", "Fischmarkt Grosshandel", "Harz Automotive Parts", "Bremer Tabakhandel"]
for d in BDAYS:
    for _ in range(R.randint(4, 12)):
        c = R.choice(CUSTS)
        bank.append((d, {"dc": "C", "amount": round(R.uniform(900, 65000), 2), "eref": f"RE{d:%y}{R.randint(10000, 99999)}",
                         "text": "SEPA-GUTSCHRIFT", "purpose": f"Rechnung KGF-{d:%y}-{R.randint(10000, 99999)}",
                         "bic": R.choice(BANKS_DE)[1], "iban": de_iban()[0], "name": c.upper(), "code": "166"}))
    if d.day in (27, 28) and d.month and R.random() < 0.6:
        bank.append((d, {"dc": "D", "amount": round(R.uniform(310000, 340000), 2), "eref": f"GEHALT{d:%Y%m}",
                         "text": "SAMMLER-UEBERWEISUNG", "purpose": f"Gehaelter {d:%m/%Y}", "bic": "", "iban": "",
                         "name": "SAMMLERAUFTRAG", "code": "191"}))
bank.sort(key=lambda x: (x[0], x[1]["dc"], x[1]["eref"]))
bal = 1_850_000.00
by_day = {}
for vd, e in bank:
    by_day.setdefault(vd, []).append(e)
seq = 0
for d in BDAYS:
    ents = by_day.get(d, [])
    seq += 1
    open_bal = bal
    lines = [f":20:STMT{d:%Y%m%d}", f":25:COBADEFFXXX/0123456789", f":28C:{seq:05d}/001",
             f":60F:{'C' if bal >= 0 else 'D'}{d:%y%m%d}EUR{abs(bal):.2f}".replace(".", ",")]
    for e in ents:
        amt = f"{e['amount']:.2f}".replace(".", ",")
        typ = "NTRF" if e["dc"] == "D" or e["code"] == "166" else "NRTI"
        lines.append(f":61:{d:%y%m%d}{d:%m%d}{e['dc']}{amt}{typ}NONREF//{e['eref'][:16]}")
        sub = f"?00{e['text']}?20EREF+{e['eref']}?21SVWZ+{e['purpose'][:27]}"
        rest = e["purpose"][27:]
        k = 22
        while rest and k <= 29:
            sub += f"?{k}{rest[:27]}"
            rest = rest[27:]
            k += 1
        if e["bic"]:
            sub += f"?30{e['bic']}?31{e['iban']}"
        sub += f"?32{e['name'][:27]}"
        lines.append(f":86:{e['code']}{sub}")
        bal += e["amount"] if e["dc"] == "C" else -e["amount"]
    lines.append(f":62F:{'C' if bal >= 0 else 'D'}{d:%y%m%d}EUR{abs(bal):.2f}".replace(".", ","))
    write(f"bank/statements/{d:%Y}/{d:%m}/MT940_{d:%Y%m%d}.sta", "\r\n".join(lines) + "\r\n-\r\n")

# ----------------------------------------------------------------------------------------------------------------
# Invoice register (monthly xlsx), HR, IT assets, tickets, policy, FX, e-mail
# ----------------------------------------------------------------------------------------------------------------
by = {}
for i in invoices:
    by.setdefault((i["post"].year, i["post"].month), []).append(i)
for (y, m), lst in sorted(by.items()):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{y}-{m:02d}"
    ws.append(["Beleg", "Kreditor", "Rechnungsnr", "Rechnungsdatum", "Buchungsdatum", "Betrag", "Waehrung", "Faellig",
               "Erfasst von", "Freigabe 1", "Freigabe 2", "Status"])
    for i in sorted(lst, key=lambda x: x["doc"]):
        st = "bezahlt" if i["doc"] in paid else "offen"
        ws.append([i["doc"], i["vid"], i["no"], i["date"], i["post"], i["amount"], i["cur"], i["due"], i["entered"],
                   i["appr"][0], i["appr"][1] if len(i["appr"]) > 1 else None, st])
    save_xlsx(wb, f"ap/invoices/Rechnungseingang_{y}-{m:02d}.xlsx")

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Mitarbeiter"
ws.append(["Personalnr", "Vorname", "Nachname", "Benutzer", "Abteilung", "Funktion", "Strasse", "PLZ", "Ort", "Eintritt"])
for e in employees:
    ws.append([e["id"], e["first"], e["last"], e["user"], e["dept"], e["role"], e["street"], e["plz"], e["city"],
               date(2010 + R.randint(0, 14), R.randint(1, 12), 1)])
save_xlsx(wb, "hr/mitarbeiter.xlsx")
for y in (2025, 2026):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Abwesenheiten {y}"
    ws.append(["Personalnr", "Von", "Bis", "Art"])
    for a in sorted(absences, key=lambda x: (x[1], x[0])):
        if a[1].year == y:
            ws.append([a[0], a[1], a[2], a[3]])
    save_xlsx(wb, f"hr/abwesenheiten_{y}.xlsx")
write("hr/coi_declarations.csv", csv_text(["employee_id", "declared", "related_party", "relationship", "note"],
      [[SK["id"], "2019-02-01", "Kroll Catering & Events", "spouse is owner", "SK does not approve invoices of this vendor"],
       [FV["id"], "2021-06-15", "Rhein-Ruhr Leasing AG", "shareholding < 1%", ""]]))
hosts = []
for e in employees:
    hosts.append([e["host"], e["id"], "Hamburg HQ" if e["dept"] in ("Finance", "IT", "HR", "Sales") else "Depot Waltershof",
                  "Notebook" if "-NB-" in e["host"] else "Desktop"])
hosts += [["KGF-WS-0219", "", "Hamburg HQ", "Desktop (spare)"], ["KGF-TS-0001", "", "Hamburg HQ", "Terminal server"]]
write("it/assets.csv", csv_text(["hostname", "assigned_to", "location", "type"], sorted(hosts)))

tickets = []
USERNAME = {e["user"]: e["name"] for e in employees}
for vid, d, who_u, nib in LEGIT:
    v = VID[vid]
    who = {"name": USERNAME[who_u]}
    tickets.append((datetime(d.year, d.month, d.day, 9, 5), f"Bank details change {v['name']}",
                    f"Vendor {vid} {v['name']} asked by letter for new bank details (IBAN {fmt_iban(nib)}). Callback to "
                    f"the number on file done by {'Lars Meier' if who_u != 'skroll' else 'Anke Neumann'}; vendor confirmed. "
                    f"Change entered by {who['name']}, second check by {'Sabine Kroll' if who_u != 'skroll' else 'Frank Vogel'}. Change approved.", "closed"))
tickets.append((datetime(2025, 6, 2, 11, 20), "Bank details change Nordhafen Stevedoring",
                "E-mail from accounts@nordhafen-stevedoring.example asking to pay to a new account (NL). Callback to the number "
                "on file: Nordhafen never sent it. Fraud attempt, domain blocked, no change made.", "closed"))
tickets.append((datetime(2025, 9, 3, 7, 0), "ERP change log stopped",
                "Change documents for vendor master are not written: table CDHDR_EXT full. Logging suspended until the "
                "archive job has run.", "closed"))
tickets.append((datetime(2025, 10, 2, 14, 45), "ERP change log stopped", "Archive done, logging resumed. Changes "
                "made between 3 Sep and 2 Oct are not in the change log; the transaction statistics (STAD) still show "
                "who ran which transaction.", "closed"))
tickets.append((datetime(2026, 5, 28, 15, 2), "Halberg: payment not received",
                "Halberg Industrietechnik says invoice HI-2026-0331 was never paid. ERP shows it paid in a run in April.",
                "open"))
for _ in range(140):
    d = R.choice(BDAYS)
    tickets.append((datetime(d.year, d.month, d.day, R.randint(7, 17), R.randint(0, 59)), R.choice(
        ["Printer on floor 2", "Password reset", "Excel crashes", "VPN slow", "New monitor", "ERP authorisation FBL1N",
         "Laptop docking", "Mailbox full"]), "Done.", "closed"))
tickets.sort(key=lambda x: x[0])
for i, (ts, subj, body, st) in enumerate(tickets):
    write(f"tickets/T-{25000 + i * 3}.txt", f"Ticket T-{25000 + i * 3}\nOpened: {ts:%Y-%m-%d %H:%M}\nSubject: {subj}\n"
                                             f"Status: {st}\n\n{body}\n")

write("policies/AP_Richtlinie_v3.md", """# Accounts payable policy (v3, valid from 1 January 2024)

1. Invoices are entered by the AP clerks. An invoice of less than EUR 5,000.00 (gross, or its EUR equivalent) needs one
   approval by the AP team lead. From EUR 5,000.00 a second approval by the CFO is required.
2. Vendor master data is maintained by the AP team. A change of bank details needs a written request from the vendor and
   a call-back to a phone number already on file, done and documented in a ticket by someone other than the person who
   makes the change.
3. Payment runs are executed by Treasury on Tuesdays and Fridays.
4. Nobody may approve invoices of a vendor in which they or a relative have an interest (see conflict of interest
   declarations).
""")
rows = []
for d in days(START, END):
    if (d, "GBP") in FX and d.weekday() < 5:
        rows.append([d.isoformat()] + [f"{FX[(d, c)]:.4f}" for c in ("USD", "GBP", "CHF", "DKK", "PLN")])
write("fx/ecb_reference_rates.csv", csv_text(["date", "USD", "GBP", "CHF", "DKK", "PLN"], rows))

mails = []


def mail(ts, frm, to, subj, body):
    mails.append((ts, frm, to, subj, body))


mail(datetime(2025, 6, 2, 9, 41), "accounts@nordhafen-stevedoring.example", "kreditoren@kessgrove.example",
     "Change of bank details", "Dear partner,\nplease note our new bank account with immediate effect:\nIBAN NL18 ABNA "
     "0417 1643 00\nKind regards\nNordhafen Stevedoring accounts")
for vid, d, who, nib in LEGIT:
    v = VID[vid]
    mail(datetime(d.year, d.month, d.day, 8, 12) - timedelta(days=3), f"buchhaltung@{v['name'].split()[0].lower()}.example",
         "kreditoren@kessgrove.example", "Neue Bankverbindung", f"Sehr geehrte Damen und Herren,\nab sofort bitten wir um "
         f"Zahlung auf unser neues Konto IBAN {fmt_iban(nib)}. Ein Schreiben auf Briefpapier liegt bei.\n\n{v['name']}")
mail(datetime(2025, 9, 3, 7, 22), "it-service@kessgrove.example", "finance@kessgrove.example", "ERP change log",
     "Vendor master change documents are not written at the moment (table full). We will archive and switch logging "
     "back on as soon as possible.")
mail(datetime(2025, 10, 2, 15, 1), "it-service@kessgrove.example", "finance@kessgrove.example", "RE: ERP change log",
     "Logging is back on. Changes from 3 Sep to today are not in the change log, sorry.")
mail(datetime(2025, 10, 28, 10, 4), "it-service@kessgrove.example", "finance@kessgrove.example",
     "Vendor master export format", "From the November month-end the vendor master export comes from the new reporting "
     "server (German column names, semicolon separated).")
mail(datetime(2026, 5, 28, 14, 31), "debitoren@halberg-industrietechnik.example", "kreditoren@kessgrove.example",
     "Offene Rechnung HI-2026-0331", "Sehr geehrte Damen und Herren,\nunsere Rechnung HI-2026-0331 ueber EUR 48.210,00 "
     "ist trotz Faelligkeit nicht bei uns eingegangen. Ihr Avis nennt eine Zahlung Ende April. Bitte pruefen Sie das.\n"
     "Unser Konto ist unveraendert.\n\nHalberg Industrietechnik GmbH")
mail(datetime(2026, 6, 3, 9, 15), "debitoren@brandt-hafenlogistik.example", "kreditoren@kessgrove.example",
     "Kontoauszug / Saldenbestaetigung", "Anbei unsere Saldenbestaetigung zum 31.05. Wir vermissen zwei Zahlungen "
     "aus September 2025 und Februar 2026.")
mail(datetime(2026, 6, 10, 16, 0), "f.vogel@kessgrove.example", "audit@hanse-wp.example", "Sonderpruefung Kreditoren",
     "Bitte pruefen Sie alle Kreditorenzahlungen seit Januar 2025. Unterlagen liegen im Datenraum.")
for _ in range(620):
    d = R.choice(BDAYS)
    v = R.choice(vendors[:-1])
    kind = R.random()
    if kind < 0.5:
        mail(datetime(d.year, d.month, d.day, R.randint(7, 18), R.randint(0, 59)), f"rechnung@{v['name'].split()[0].lower()}.example",
             "kreditoren@kessgrove.example", f"Rechnung {R.randint(10000, 99999)}", f"Anbei unsere Rechnung.\n{v['name']}")
    elif kind < 0.75:
        e = R.choice(FIN)
        mail(datetime(d.year, d.month, d.day, R.randint(7, 18), R.randint(0, 59)), f"{e['user']}@kessgrove.example",
             "finance@kessgrove.example", R.choice(["Zahllauf Freitag", "Monatsabschluss", "Kurze Frage", "Urlaub",
                                                    "Skonto", "Mahnung"]), R.choice(["Bitte bis morgen.", "Erledigt.",
                                                                                     "Siehe Anhang.", "Danke!"]))
    else:
        mail(datetime(d.year, d.month, d.day, R.randint(7, 18), R.randint(0, 59)), f"mahnung@{v['name'].split()[0].lower()}.example",
             "kreditoren@kessgrove.example", "Zahlungserinnerung", f"Wir erinnern an die offene Rechnung.\n{v['name']}")
mails.sort(key=lambda x: x[0])
for i, (ts, frm, to, subj, body) in enumerate(mails):
    write(f"email/{ts:%Y-%m}/{ts:%Y%m%d%H%M}_{i:04d}.eml", f"From: {frm}\nTo: {to}\nSubject: {subj}\n"
          f"Date: {ts:%a, %d %b %Y %H:%M:00} +0100\nMessage-ID: <{i:05d}.{ts:%Y%m%d%H%M}@kessgrove.example>\n\n{body}\n")

write("README.txt", """Kessgrove Freight GmbH - data room for the special audit of vendor payments (Jan 2025 - Jun 2026)
===============================================================================================

  erp/vendor_master/   month-end exports of the vendor master
  erp/audit/           vendor master change documents (field level)
  erp/tcode_log/       ERP transaction statistics (who ran which transaction, from which terminal)
  ap/invoices/         incoming invoice register, by posting month
  ap/payment_runs/     payment files sent to the bank (see FORMAT.md)
  bank/                daily MT940 statements of the main EUR account, and bank upload reports
  hr/                  staff list, absence calendars, conflict of interest declarations
  it/                  asset register
  tickets/             service desk tickets
  policies/            AP policy
  fx/                  ECB reference rates
  email/               mailbox kreditoren@ and finance@ (excerpt)

All times are UTC unless a file says otherwise.
""")

# ----------------------------------------------------------------------------------------------------------------
# Answers
# ----------------------------------------------------------------------------------------------------------------
def addr_key(street, plz):
    return (re.sub(r"\s*/.*$", "", street).lower(), plz)


emp_addr = {addr_key(e["street"], e["plz"]): e for e in employees}
matches = sorted(v["id"] for v in vendors if addr_key(v["street"], v["plz"]) in emp_addr)
assert matches == sorted([SHELL["id"], KROLLCAT["id"]]), matches
hal = next(f for f in fraud_payments if f["no"] == "HI-2026-0331")
hal_change = next(c for c in changes if c["vid"] == HALBERG["id"] and c["kind"] == "fraud-set" and c["field"] == "iban")
users = sorted({c["user"] for c in changes if c["kind"] in ("fraud-set", "fraud-revert")})
net = round(sum(f["eur"] for f in fraud_payments) - sum(f["eur"] for f in fraud_payments if f.get("returned")), 2)
shell_total = round(sum(p["eur"] for p in shell_payments), 2)
ANSWER = {
    "q1": hal["iban"],
    "q2": hal_change["user"],
    "q3": TB["name"],
    "q4": sorted({f["vid"] for f in fraud_payments}),
    "q5": len(fraud_payments),
    "q6": sorted({f["iban"] for f in fraud_payments}),
    "q7": min(f["vd"] for f in fraud_payments).isoformat(),
    "q8": net,
    "q9": SHELL["id"],
    "q10": shell_total,
    "q11": sum(len(p["invs"]) for p in shell_payments),
    "q12": sorted({c["ts"].date().isoformat() for c in changes if c["kind"] in ("fraud-set", "fraud-revert")}),
}
audited = [c for c in changes if c["kind"] in ("fraud-set",) and not (AUDIT_GAP[0] <= c["ts"] <= AUDIT_GAP[1])]
snap_visible = [f for f in fraud_payments if f["iban"] in snap_ibans[f["vid"]]]
TRAPS = {
    "fraud_payments": [(f["no"], f["vid"], f["eur"], str(f["vd"]), f["cur"], f["amount"]) for f in fraud_payments],
    "trap_q4_audit_log_only": sorted({c["vid"] for c in audited if c["field"] == "iban"}),
    "trap_q4_snapshot_diff_only": sorted({f["vid"] for f in snap_visible}),
    "trap_q4_with_legit_changes": sorted({f["vid"] for f in fraud_payments} | {l[0] for l in LEGIT}),
    "trap_q5_payrun_files_incl_resend": len(fraud_payments) + 1,
    "trap_q7_audit_log_first": min(f["vd"] for f in fraud_payments if f["vid"] in {c["vid"] for c in audited} and f["vd"] > date(2025, 10, 2)).isoformat(),
    "trap_q8_gross_no_return": round(sum(f["eur"] for f in fraud_payments), 2),
    "trap_q8_payrun_amounts_as_eur": round(sum(f["amount"] for f in fraud_payments) - sum(f["eur"] for f in fraud_payments if f.get("returned")), 2),
    "trap_q8_incl_resend": round(net + next(f["eur"] for f in fraud_payments if f["no"] == DUP_RUN_FRAUD), 2),
    "trap_q9_coi_vendor": KROLLCAT["id"],
    "trap_q10_invoice_total_incl_unpaid": round(sum(i["amount"] for i in shell_inv), 2),
    "trap_q11_all_shell_invoices": len(shell_inv),
    "trap_q12_audit_log_only": sorted({c["ts"].date().isoformat() for c in changes if c["kind"] in ("fraud-set", "fraud-revert")
                                       and not (AUDIT_GAP[0] <= c["ts"] <= AUDIT_GAP[1])}),
    "trap_q12_incl_own_account_changes": sorted({c["ts"].date().isoformat() for c in changes if c["term"] == TB["host"]}),
}
print(json.dumps(TRAPS, default=str))
print(json.dumps(ANSWER))
