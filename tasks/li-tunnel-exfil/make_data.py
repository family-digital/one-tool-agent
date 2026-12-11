#!/usr/bin/env python3
"""Write data/ for li-tunnel-exfil from scratch, next to this file.

Deterministic: fixed seeds, no wall clock, no set iteration over strings. The ground truth is taken
from the generator's own state and printed as the last line (one JSON object).
"""
import base64
import csv
import io
import ipaddress
import json
import os
import re
import shutil
import struct
import zipfile
import random
from datetime import datetime, timedelta

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(20260211)

T0 = datetime(2026, 2, 2)
NDAYS = 28
DAYS = [T0 + timedelta(days=i) for i in range(NDAYS)]
OSLO = timedelta(hours=1)  # Europe/Oslo in February is CET, UTC+1
MAILDOM = "nordvik.example"
ADDOM = "NVH"
DOMSID = (21, 3421178512, 2280645717, 1170893363)


def T(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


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
    fixed = datetime(2026, 3, 2, 9, 0, 0)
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
                data = re.sub(rb"<dcterms:modified([^>]*)>[^<]*<", rb"<dcterms:modified\1>2026-03-02T09:00:00Z<", data)
                data = re.sub(rb"<dcterms:created([^>]*)>[^<]*<", rb"<dcterms:created\1>2026-03-02T09:00:00Z<", data)
            info = zipfile.ZipInfo(name, date_time=(2026, 3, 2, 9, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    write_bytes(path, out.getvalue())


def fold(s):
    for a, b in (("ø", "o"), ("å", "a"), ("æ", "ae"), ("Ø", "O"), ("Å", "A"), ("Æ", "Ae"), ("é", "e")):
        s = s.replace(a, b)
    return s


def syslog_ts(t):
    return f"{t:%b} {t.day:2d} {t:%H:%M:%S}"


def iso_z(t, ms=True):
    if ms:
        return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch(t):
    return (t - datetime(1970, 1, 1)).total_seconds()


def rand_time(day, h0, h1, rng=R):
    return day + timedelta(seconds=rng.uniform(h0 * 3600, h1 * 3600))


def is_workday(day):
    return day.weekday() < 5


# ----------------------------------------------------------------------------------------------
# People, accounts, hosts
# ----------------------------------------------------------------------------------------------
FIRST = ["Anders", "Bjørn", "Eirik", "Fredrik", "Geir", "Håkon", "Jon", "Knut", "Nils", "Ola", "Per",
         "Rune", "Sindre", "Stian", "Thomas", "Tor", "Vegard", "Øyvind", "Kristian", "Martin", "Espen",
         "Jørgen", "Sverre", "Arne", "Trond", "Erlend", "Anne", "Berit", "Camilla", "Elin", "Hanne", "Ida",
         "Kari", "Lene", "Marit", "Nina", "Ragnhild", "Tone", "Unni", "Vibeke", "Åse", "Hilde", "Kristin",
         "Line", "Maria", "Sofie", "Tuva", "Eva", "Guro", "Liv", "Mona", "Randi", "Siri", "Turid", "Astrid"]
LAST = ["Andersen", "Bakke", "Berg", "Dahl", "Eide", "Fjeld", "Halvorsen", "Hansen", "Haugen", "Holm",
        "Jensen", "Johansen", "Karlsen", "Kristiansen", "Larsen", "Lie", "Lund", "Myhre", "Nilsen",
        "Nygaard", "Olsen", "Pedersen", "Rønning", "Sandvik", "Solheim", "Strand", "Sæther", "Tangen", "Vik",
        "Bjerke", "Ellingsen", "Fossum", "Gundersen", "Hagen", "Iversen", "Jacobsen", "Knutsen", "Lien",
        "Mathisen", "Nordby", "Ruud", "Skaug", "Tveit", "Wold", "Berge", "Engen", "Rustad", "Hovland"]
DEPTS = [("Survey", "SUR", 24, "laptop"), ("GIS", "GIS", 14, "desktop"), ("Engineering", "ENG", 20, "desktop"),
         ("IT", "IT", 6, "desktop"), ("Finance", "FIN", 8, "desktop"), ("Sales", "SALES", 11, "laptop"),
         ("HR", "HR", 4, "desktop"), ("Management", "MGT", 5, "laptop"), ("Fleet", "FLT", 12, "laptop")]
FLOOR = {"SUR": 3, "GIS": 4, "ENG": 3, "IT": 2, "FIN": 2, "SALES": 4, "HR": 2, "MGT": 5, "FLT": 5}
TITLES = {"Survey": ["Surveyor", "Senior Surveyor", "Hydrographer", "Survey Party Chief"],
          "GIS": ["GIS Analyst", "Senior GIS Analyst", "Data Processor"],
          "Engineering": ["Engineer", "Senior Engineer", "Project Engineer", "Geophysicist"],
          "IT": ["IT Engineer", "Systems Administrator", "Service Desk"],
          "Finance": ["Accountant", "Controller", "Payroll Officer"],
          "Sales": ["Account Manager", "Bid Manager", "Sales Engineer"],
          "HR": ["HR Advisor", "HR Manager"],
          "Management": ["Managing Director", "Operations Director", "CFO", "Head of Projects"],
          "Fleet": ["Vessel Master", "Deck Officer", "Marine Coordinator", "Fleet Manager"]}

FIXED = {  # (dept, index in dept) -> (first, last)
    ("GIS", 3): ("Ingrid", "Solberg"),
    ("GIS", 6): ("Lars", "Moen"),
    ("Survey", 7): ("Mats", "Ødegård"),
    ("Sales", 9): ("Henrik", "Aas"),
    ("IT", 0): ("Kjetil", "Brekke"),
    ("IT", 1): ("Silje", "Lund"),
}

people = []
used_names = set()
used_users = set()
emp_no = 1040
for dept, code, n, kind in DEPTS:
    for i in range(n):
        if (dept, i) in FIXED:
            first, last = FIXED[(dept, i)]
        else:
            while True:
                first, last = R.choice(FIRST), R.choice(LAST)
                if (first, last) not in used_names:
                    break
        used_names.add((first, last))
        base = (fold(first)[0] + fold(last)).lower().replace(" ", "")
        user = base
        k = 1
        while user in used_users:
            k += 1
            user = (fold(first)[:k] + fold(last)).lower()
        used_users.add(user)
        emp_no += R.randint(1, 9)
        people.append({"emp": f"E{emp_no}", "first": first, "last": last, "name": f"{first} {last}",
                       "user": user, "dept": dept, "code": code, "kind": kind, "idx": i,
                       "title": R.choice(TITLES[dept]), "rid": None})

byname = {p["name"]: p for p in people}
INGRID = byname["Ingrid Solberg"]
LARS = byname["Lars Moen"]
MATS = byname["Mats Ødegård"]
HENRIK = byname["Henrik Aas"]
KJETIL = byname["Kjetil Brekke"]
SILJE = byname["Silje Lund"]
assert INGRID["user"] == "isolberg" and MATS["user"] == "modegard", (INGRID["user"], MATS["user"])
INGRID_NEW = "ihaugland"
RENAME_T = T("2026-02-16 10:22:31")

rid = 1104
for p in people:
    rid += R.randint(1, 5)
    p["rid"] = rid
SVC = [
    {"user": "svc_nassync", "name": "NAS Sync Service", "rid": 1609},
    {"user": "svc_backup", "name": "Backup Service", "rid": 1610},
    {"user": "svc_scan", "name": "Scan to Folder", "rid": 1611},
    {"user": "svc_sql", "name": "SQL Service", "rid": 1612},
]
ADMINS = [KJETIL, SILJE]


def sid_bytes(r):
    subs = list(DOMSID) + [r]
    return struct.pack("<BB", 1, len(subs)) + (5).to_bytes(6, "big") + b"".join(struct.pack("<I", s) for s in subs)


SID = {p["user"]: sid_bytes(p["rid"]) for p in people}
for s in SVC:
    SID[s["user"]] = sid_bytes(s["rid"])
SID[INGRID_NEW] = SID["isolberg"]


OTHER_RENAMED = next(p for p in people if p["dept"] == "Finance" and p["idx"] == 2)
OTHER_RENAME_T = T("2026-02-23 09:12:44")
OTHER_NEW = OTHER_RENAMED["user"] + "2"
SID[OTHER_NEW] = SID[OTHER_RENAMED["user"]]


def acct(p, t):
    """The account name of a person at time t (Ingrid is renamed on 16 Feb, one Finance user on 23 Feb)."""
    if p is INGRID and t >= RENAME_T:
        return INGRID_NEW
    if p is OTHER_RENAMED and t >= OTHER_RENAME_T:
        return OTHER_NEW
    return p["user"]


# hosts
SERVERS = {"DC01": "10.10.0.11", "DC02": "10.10.0.12", "NS1": "10.10.0.53", "NS2": "10.10.0.54",
           "DHCP01": "10.10.0.67", "FS01": "10.10.1.11", "FS02": "10.10.1.12", "NAS01": "10.10.1.20",
           "BKP01": "10.10.1.30", "TS01": "10.10.2.11", "TS02": "10.10.2.12", "PROXY-01": "10.10.3.8",
           "PROXY-02": "10.10.3.9", "VPNGW01": "10.10.4.1", "MAIL01": "10.10.5.25", "SQL01": "10.10.6.10"}
SERVER_IP = {k: v for k, v in SERVERS.items()}
TS02_IP = SERVERS["TS02"]
NAS_IP = SERVERS["NAS01"]
BKP_IP = SERVERS["BKP01"]


def mac(rng=R):
    return "3c:52:82:" + ":".join(f"{rng.randint(0, 255):02x}" for _ in range(3))


hosts = []  # dicts: name, kind, mac, owner, sticky_ip
dept_counter = {}
for p in people:
    code = p["code"]
    dept_counter[code] = dept_counter.get(code, 0) + 1
    num = dept_counter[code]
    kind = p["kind"]
    if p is INGRID:
        kind = "laptop"
    prefix = "LT" if kind == "laptop" else "WS"
    hn = f"{prefix}-{code}-{num:02d}"
    p["host"] = hn
    p["kind"] = kind
    hosts.append({"name": hn, "kind": kind, "mac": mac(), "owner": p, "floor": FLOOR[code]})
# fix specific names
for h in hosts:
    if h["owner"] is INGRID:
        h["name"] = "LT-GIS-04"
        INGRID["host"] = "LT-GIS-04"
    if h["owner"] is LARS:
        h["name"] = "WS-GIS-07"
        LARS["host"] = "WS-GIS-07"
    if h["owner"] is HENRIK:
        h["name"] = "LT-SALES-22"
        HENRIK["host"] = "LT-SALES-22"
names = [h["name"] for h in hosts]
assert len(names) == len(set(names)), "duplicate host names"
HOST = {h["name"]: h for h in hosts}
PRINTERS = [{"name": f"PRN-{f}{c}", "ip": f"10.20.9.{10 + i}", "mac": mac()} for i, (f, c) in
            enumerate([(2, "A"), (3, "A"), (3, "B"), (4, "A"), (5, "A")])]

# sticky addresses
wifi_used = {"10.30.1.88", "10.20.4.31", "10.20.4.53", "10.20.4.54"}
for h in hosts:
    if h["kind"] == "desktop":
        fl = h["floor"]
        while True:
            ip = f"10.20.{fl}.{R.randint(10, 49)}"
            if ip not in wifi_used:
                break
        h["ip"] = ip
        wifi_used.add(ip)
    else:
        while True:
            ip = f"10.30.{R.randint(0, 3)}.{R.randint(10, 250)}"
            if ip not in wifi_used:
                break
        h["ip"] = ip
        wifi_used.add(ip)
HOST["LT-GIS-04"]["ip"] = "10.30.1.88"
HOST["WS-GIS-07"]["ip"] = "10.20.4.31"
GIS07_NEW_IP = "10.20.4.53"
GIS07_SWITCH = T("2026-02-19 15:44:09")
SALES22_DOCK = {DAYS[i]: "10.20.4.53" for i in (15, 16)}  # 17 and 18 Feb docked on floor 4
for i in (21, 22, 24):
    SALES22_DOCK[DAYS[i]] = "10.20.4.54"

# who uses what
for p in people:
    p["vpn"] = p["dept"] in ("Survey", "Sales", "Management", "Fleet") or (
        p["dept"] in ("GIS", "Engineering", "Finance", "IT") and R.random() < 0.45)
    p["home_ip"] = None
    p["ts"] = "TS02" if p["dept"] in ("GIS", "Engineering") else ("TS01" if p["dept"] == "Finance" else None)
INGRID["vpn"] = True
MATS["vpn"] = True
HENRIK["vpn"] = True

# Employees connect from home, mobile networks and hotels through these networks of real Norwegian and Swedish
# ISPs, a role that says nothing of them. The hosting providers are invented, and so are their networks and every
# address the scenario gives one, all in the documentation ranges (RFC 5737); every network number is a
# documentation ASN (RFC 5398).
RESIDENTIAL = [("84.212.0.0", 16, "AS64496", "Fjordnett Bredband AS", "NO", "residential"),
               ("88.88.0.0", 16, "AS64497", "Kystlinje Fiber AS", "NO", "residential"),
               ("46.9.0.0", 16, "AS64498", "Nordmobil Telecom", "NO", "mobile"),
               ("109.247.0.0", 16, "AS64499", "Fjellnett AS", "NO", "residential"),
               ("77.16.0.0", 16, "AS64500", "Nordmobil Telecom", "NO", "mobile"),
               ("62.249.160.0", 19, "AS64501", "Hotelnet Scandinavia", "SE", "business"),
               ("195.159.0.0", 16, "AS64502", "Vestnett Bedrift", "NO", "business")]
HOSTING = [("192.0.2.0", 26, "AS64503", "Hostvard Cloud BV", "NL", "hosting"),
           ("192.0.2.64", 26, "AS64504", "Kumo VPS GmbH", "DE", "hosting"),
           ("198.51.100.128", 27, "AS64504", "Kumo VPS GmbH", "DE", "hosting"),
           ("198.51.100.64", 27, "AS64505", "ShieldTunnel AB", "SE", "hosting"),
           ("192.0.2.128", 26, "AS64506", "Ostwerk Online", "DE", "hosting"),
           ("198.51.100.192", 26, "AS64507", "Driftwave Cloud", "US", "hosting")]


def rand_in(base, bits, rng=R):
    a = [int(x) for x in base.split(".")]
    n = (a[0] << 24) | (a[1] << 16) | (a[2] << 8) | a[3]
    span = 1 << (32 - bits)
    v = n + rng.randint(1, span - 2)
    return ".".join(str((v >> s) & 255) for s in (24, 16, 8, 0))


for p in people:
    if p["vpn"]:
        base, bits = R.choice(RESIDENTIAL[:4])[:2]
        p["home_ip"] = rand_in(base, bits)
INGRID["home_ip"] = "84.212.77.140"
COMMERCIAL_VPN_USER = next(p for p in people if p["dept"] == "Sales" and p is not HENRIK)
X1, X2, X3 = "192.0.2.13", "192.0.2.105", "198.51.100.147"
SHIELD_IPS = ["198.51.100.78", "198.51.100.75"]
SIM_IP = "203.0.113.31"  # the phishing-simulation vendor's mail server
# The vendors' mail servers: documentation addresses outside every network above, in a fixed shuffle. Each is
# drawn as four numbers, as a random public address would be, and the same draws give the same address.
MAIL_POOL = [str(a) for net in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
             for a in ipaddress.ip_network(net).hosts()
             if str(a) != SIM_IP and not any(a in ipaddress.ip_network(f"{h[0]}/{h[1]}") for h in HOSTING)]
random.Random(5737).shuffle(MAIL_POOL)
mail_ip = {}  # four draws -> address


def vendor_ip():
    drawn = (R.randint(80, 200), R.randint(1, 250), R.randint(1, 250), R.randint(1, 250))
    if drawn not in mail_ip:
        if len(mail_ip) == len(MAIL_POOL):
            raise SystemExit(f"vendor_ip: more than {len(MAIL_POOL)} vendor mail servers drawn, and the documentation "
                             "ranges outside the hosting networks hold no more")
        mail_ip[drawn] = MAIL_POOL[len(mail_ip)]
    return mail_ip[drawn]

# ----------------------------------------------------------------------------------------------
# Containers for every log source
# ----------------------------------------------------------------------------------------------
proxy = {"proxy-01": [], "proxy-02": []}  # (t, line)
winsec = []  # dicts
fal = {"fs01": [], "fs02": []}  # dicts
dns = []  # dict(t, res, client, port, qname, qtype, rpz)
vpn = []  # (t_utc, msg)
dhcp = []  # (t, line)
mails = []  # (t, filename-ish, text)
mailgw = []  # rows
tickets = []  # (num, text)
adaudit = []  # rows

# ----------------------------------------------------------------------------------------------
# DHCP: presence and addresses
# ----------------------------------------------------------------------------------------------
presence = {}  # (host, day) -> (arrive, leave) UTC, laptops only; desktops always on
LEASE = timedelta(hours=8)


def dhcp_line(t, msg):
    dhcp.append((t, f"{syslog_ts(t)} dhcp01 dhcpd[911]: {msg}"))


def relay_for(ip):
    a = ip.split(".")
    return f"{a[0]}.{a[1]}.{a[2]}.1"


def dhcp_full(t, h, ip):
    m, n, rl = h["mac"], h["name"], relay_for(ip)
    dhcp_line(t, f"DHCPDISCOVER from {m} ({n}) via {rl}")
    dhcp_line(t + timedelta(milliseconds=R.randint(5, 40)), f"DHCPOFFER on {ip} to {m} ({n}) via {rl}")
    t2 = t + timedelta(milliseconds=R.randint(300, 900))
    dhcp_line(t2, f"DHCPREQUEST for {ip} ({SERVERS['DHCP01']}) from {m} ({n}) via {rl}")
    dhcp_line(t2 + timedelta(milliseconds=R.randint(2, 30)), f"DHCPACK on {ip} to {m} ({n}) via {rl}")


def dhcp_renew(t, h, ip):
    m, n, rl = h["mac"], h["name"], relay_for(ip)
    dhcp_line(t, f"DHCPREQUEST for {ip} from {m} ({n}) via {rl}")
    dhcp_line(t + timedelta(milliseconds=R.randint(2, 30)), f"DHCPACK on {ip} to {m} ({n}) via {rl}")


def dhcp_release(t, h, ip):
    dhcp_line(t, f"DHCPRELEASE of {ip} from {h['mac']} ({h['name']}) via eth1 (found)")


VPN_DECOY_FIN = next(p for p in people if p["dept"] == "Finance" and p["idx"] == 0)
VPN_DECOY_ENG = next(p for p in people if p["dept"] == "Engineering" and p["idx"] == 1)
# a few people are away on given days (travel, leave)
away = {}
for p in people:
    for d in DAYS:
        if is_workday(d) and R.random() < (0.35 if p["kind"] == "laptop" else 0.07):
            away[(p["name"], d)] = True
for d in DAYS[17:20]:  # Henrik travels 19-21 Feb
    away[(HENRIK["name"], d)] = True
away.pop((INGRID["name"], DAYS[9]), None)  # Ingrid is in the office on 11 Feb
away[(INGRID["name"], DAYS[17])] = False
for i in (3, 6, 12, 14, 20, 23):  # Ingrid works from home on these days
    away[(INGRID["name"], DAYS[i])] = True
away.pop((MATS["name"], DAYS[9]), None)
away[(VPN_DECOY_FIN["name"], DAYS[9])] = True
for d in DAYS[17:]:  # Lars is on leave from 19 Feb (his workstation is re-imaged that afternoon)
    away[(LARS["name"], d)] = True
away[(VPN_DECOY_ENG["name"], DAYS[17])] = True
away.pop((HENRIK["name"], DAYS[15]), None)
away.pop((HENRIK["name"], DAYS[16]), None)


def ip_of(h, t):
    if h["name"] == "WS-GIS-07" and t >= GIS07_SWITCH:
        return GIS07_NEW_IP
    if h["name"] == "LT-SALES-22":
        d = datetime(t.year, t.month, t.day)
        if d in SALES22_DOCK:
            return SALES22_DOCK[d]
    return h["ip"]


for h in hosts:
    if h["kind"] == "desktop":
        # desktops stay on; renew every 4 hours
        t = T0 + timedelta(minutes=R.uniform(0, 200))
        if h["name"] == "WS-GIS-07":
            while t < GIS07_SWITCH - timedelta(hours=7):
                dhcp_renew(t, h, h["ip"])
                t += timedelta(hours=4, seconds=R.uniform(-30, 30))
            # re-imaged on 19 Feb (HD ticket): a new client id gets a new address
            dhcp_full(GIS07_SWITCH, h, GIS07_NEW_IP)
            t = GIS07_SWITCH + timedelta(hours=4, seconds=R.uniform(-20, 20))
            while t < T0 + timedelta(days=NDAYS):
                dhcp_renew(t, h, GIS07_NEW_IP)
                t += timedelta(hours=4, seconds=R.uniform(-30, 30))
            continue
        while t < T0 + timedelta(days=NDAYS):
            dhcp_renew(t, h, h["ip"])
            t += timedelta(hours=4, seconds=R.uniform(-30, 30))
    else:
        p = h["owner"]
        for d in DAYS:
            if not is_workday(d) or away.get((p["name"], d)):
                continue
            arrive = d + timedelta(hours=R.uniform(6.0, 8.2))
            leave = d + timedelta(hours=R.uniform(14.3, 16.6))
            presence[(h["name"], d)] = (arrive, leave)
            ip = ip_of(h, arrive)
            dhcp_full(arrive, h, ip)
            t = arrive + timedelta(hours=4, seconds=R.uniform(-30, 30))
            while t < leave:
                dhcp_renew(t, h, ip)
                t += timedelta(hours=4)
            dhcp_release(leave, h, ip)
for pr in PRINTERS:
    t = T0 + timedelta(minutes=R.uniform(0, 100))
    while t < T0 + timedelta(days=NDAYS):
        dhcp_renew(t, {"mac": pr["mac"], "name": pr["name"]}, pr["ip"])
        t += timedelta(hours=4)


def in_office(p, d):
    if not is_workday(d):
        return False
    if p["kind"] == "laptop":
        return (p["host"], d) in presence
    return not away.get((p["name"], d))


def office_window(p, d):
    if p["kind"] == "laptop":
        return presence[(p["host"], d)]
    return (d + timedelta(hours=R.uniform(6.2, 7.8)), d + timedelta(hours=R.uniform(14.5, 16.4)))


# ----------------------------------------------------------------------------------------------
# File servers: trees
# ----------------------------------------------------------------------------------------------
PROJECTS = ["P-2271 Lofoten Cable Route", "P-2280 Bodø Harbour Dredge", "P-2291 Skarv Survey",
            "P-2297 Hammerfest Outfall", "P-2304 Tern Ridge Cable Route", "P-2310 Karmøy Wind Array",
            "P-2315 Stad Ship Tunnel", "P-2322 Tromsø Port Expansion", "P-2330 Varanger Pipeline",
            "P-2333 Molde Fjord Crossing"]
SUBS = {"01_Contract": ["Contract_signed.pdf", "Scope_of_Work_rev{r}.docx", "Price_schedule.xlsx",
                        "Variation_order_{n:02d}.pdf", "Client_correspondence_{n:02d}.msg"],
        "02_Planning": ["Survey_plan_rev{r}.docx", "Line_plan_{n:02d}.dxf", "HSE_risk_assessment.docx",
                        "Vessel_schedule.xlsx", "Permit_application_{n:02d}.pdf"],
        "03_Raw\\MBES": ["Line_{n:03d}.all", "Line_{n:03d}.all", "Line_{n:03d}.all", "SVP_cast_{n:02d}.asvp"],
        "04_Processed": ["Grid_1m_block{n:02d}.tif", "Grid_0p5m_block{n:02d}.tif", "Cleaned_soundings_{n:02d}.xyz",
                         "QC_report_block{n:02d}.pdf"],
        "05_GIS": ["Route_alignment_rev{r}.shp", "Route_alignment_rev{r}.dbf", "Seabed_features.gpkg",
                   "Hazards_{n:02d}.kml", "Charts_{n:02d}.mxd"],
        "06_Reports": ["Draft_report_rev{r}.docx", "Final_report.pdf", "Appendix_{n:02d}.pdf",
                       "Client_presentation_{n:02d}.pptx"]}


def make_tree(rng):
    paths = []
    for proj in PROJECTS:
        for sub, pats in SUBS.items():
            k = rng.randint(6, 12) if sub != "03_Raw\\MBES" else rng.randint(10, 18)
            seen = set()
            for _ in range(k):
                pat = rng.choice(pats)
                name = pat.format(r=rng.choice("ABCD"), n=rng.randint(1, 60))
                if name in seen:
                    continue
                seen.add(name)
                paths.append(f"\\\\fs02\\projects\\{proj}\\{sub}\\{name}")
    for sub, k in (("basemaps", 18), ("styles", 9), ("templates", 8), ("elevation", 12)):
        for i in range(k):
            ext = {"basemaps": ".tif", "styles": ".lyrx", "templates": ".aprx", "elevation": ".tif"}[sub]
            paths.append(f"\\\\fs02\\gis\\{sub}\\{sub[:-1] if sub.endswith('s') else sub}_{i + 1:02d}{ext}")
    return paths


FS02_FILES = make_tree(R)
SIZE = {pth: (R.randint(80_000, 900_000_000) if pth.endswith(".all") or pth.endswith(".tif")
              else R.randint(9_000, 6_000_000)) for pth in FS02_FILES}
IT_SCRIPTS = ["map_drives.ps1", "printer_deploy.ps1", "nas_sync.ps1", "nas_sync.cred", "backup_rotate.ps1",
              "new_user.ps1", "offboard_user.ps1", "wsus_cleanup.ps1", "cert_renew.ps1", "gpo_report.ps1",
              "old\\nas_sync_v1.ps1", "old\\backup_rotate_2019.ps1", "old\\map_drives_2018.bat",
              "old\\inventory.vbs", "vpn_report.ps1", "dhcp_export.ps1", "license_audit.ps1"]
IT_PATHS = [f"\\\\fs01\\it$\\scripts\\{s}" for s in IT_SCRIPTS]
for pth in IT_PATHS:
    SIZE[pth] = R.randint(900, 18_000)
FS01_HOME = {}
for p in people:
    files = []
    for i in range(R.randint(4, 9)):
        nm = R.choice(["Notes", "Timesheet", "Expenses", "Draft", "Budget", "Checklist", "Minutes", "Plan"])
        ext = R.choice([".docx", ".xlsx", ".pdf", ".txt"])
        files.append(f"\\\\fs01\\home\\{p['user']}\\Documents\\{nm}_{i + 1:02d}{ext}")
    FS01_HOME[p["user"]] = files
    for f in files:
        SIZE[f] = R.randint(8_000, 3_000_000)
SCRATCH = [f"\\\\fs01\\scratch\\{d.lower()}\\{w}_{i:02d}.{e}" for d in ("gis", "eng", "survey") for i, (w, e) in
           enumerate([("export", "csv"), ("tmp_grid", "tif"), ("convert", "log"), ("clip", "shp"),
                      ("batch", "txt"), ("mosaic", "tif")])]
for f in SCRATCH:
    SIZE[f] = R.randint(10_000, 80_000_000)

fal_session_ids = {}


def fsess(server, user, ip, day):
    key = (server, user, ip, day)
    if key not in fal_session_ids:
        fal_session_ids[key] = R.randint(0x10000000, 0xFFFFFFF0)
    return fal_session_ids[key]


def fevt(server, t, op, user, ip, path, nbytes=None, status=0, session=None):
    if nbytes is None:
        nbytes = SIZE.get(path, R.randint(5000, 400000)) if op in (1, 2) else 0
    if session is None:
        session = fsess(server, user, ip, t.date())
    fal[server].append({"t": t, "op": op, "status": status, "ip": ip, "user": user, "path": path,
                        "bytes": nbytes, "session": session})


def wevt(t, computer, eid, user, ltype, ip, status="0x0"):
    winsec.append({"t": t, "computer": computer, "eid": eid, "user": user, "ltype": ltype, "ip": ip,
                   "port": R.randint(49152, 65500) if ip != "-" else 0, "status": status})


# ----------------------------------------------------------------------------------------------
# Background: office days (SIEM logons, file access, proxy, DNS)
# ----------------------------------------------------------------------------------------------
SITES = ["www.yr.no", "outlook.office365.com", "login.microsoftonline.com", "www.nrk.no", "www.kartverket.no",
         "teams.microsoft.com", "www.vg.no", "www.finn.no", "update.gis-cdn.example", "docs.qgis.org",
         "www.hydrosurvey-mag.example", "portal.kongsberg-marine.example", "www.dnb.no", "www.altinn.no",
         "github.com", "stackoverflow.com", "www.linkedin.com", "maps.barentswatch.no", "www.met.no",
         "cdn.jsdelivr.net", "fonts.gstatic.com", "www.youtube.com", "sharepoint.nordvik.example",
         "www.teledyne-reson.example", "www.caris.example", "www.vegvesen.no", "www.posten.no"]
PATHS_WEB = ["/", "/index.html", "/api/v2/forecast", "/owa/", "/common/oauth2/authorize", "/news/",
             "/static/app.js", "/static/style.css", "/search?q=multibeam+calibration", "/products/",
             "/sign-in", "/en/", "/downloads/latest", "/favicon.ico", "/images/logo.png"]
CTYPES = ["text/html", "application/json", "application/javascript", "text/css", "image/png", "image/x-icon"]


def proxy_line(px, t, ip, user, method, url, code, nbytes, ctype):
    elapsed = R.randint(15, 900)
    action = "TCP_MISS" if code != 304 else "TCP_REFRESH_UNMODIFIED"
    host = url.split("/")[2]
    proxy[px].append((t, f"{epoch(t):.3f} {elapsed:6d} {ip} {action}/{code} {nbytes} {method} {url} {user} "
                         f"HIER_DIRECT/{host} {ctype}"))


def browse(p, t, n):
    h = HOST[p["host"]]
    for _ in range(n):
        t += timedelta(seconds=R.uniform(20, 2400))
        site = R.choice(SITES)
        url = f"https://{site}{R.choice(PATHS_WEB)}"
        code = R.choice([200] * 8 + [304, 302, 404])
        if h["kind"] == "desktop":
            proxy_line("proxy-01", t, ip_of(h, t), acct(p, t), "GET", url, code, R.randint(300, 250000),
                       R.choice(CTYPES))
        else:
            proxy_line("proxy-02", t, ip_of(h, t), "-", "GET", url, code, R.randint(300, 250000), R.choice(CTYPES))
    return t


INTERNAL_NAMES = ["fs01.nvh.local", "fs02.nvh.local", "ts01.nvh.local", "ts02.nvh.local", "dc01.nvh.local",
                  "dc02.nvh.local", "mail01.nvh.local", "sql01.nvh.local", "wpad.nvh.local",
                  "_ldap._tcp.dc._msdcs.nvh.local", "proxy.nvh.local", "intranet.nvh.local"]


def dq(t, client, qname, qtype="A", res=None, rpz=False):
    if res is None:
        res = "ns1" if R.random() < 0.72 else "ns2"
    dns.append({"t": t, "res": res, "client": client, "port": R.randint(49152, 65500), "qname": qname,
                "qtype": qtype, "rpz": rpz})


def hexs(n, rng=R):
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


for d in DAYS:
    for p in people:
        if not in_office(p, d):
            continue
        h = HOST[p["host"]]
        a, b = office_window(p, d)
        ip = ip_of(h, a)
        # logon to file servers
        for fs in ("FS01", "FS02"):
            wevt(a + timedelta(seconds=R.uniform(20, 300)), fs, 4624, acct(p, a), 3, ip)
        # DNS
        for _ in range(R.randint(3, 7)):
            tq = a + timedelta(seconds=R.uniform(0, (b - a).total_seconds()))
            dq(tq, ip, R.choice(INTERNAL_NAMES), R.choice(["A", "A", "A", "SRV", "AAAA"]))
        if R.random() < 0.8:
            tq = a + timedelta(seconds=R.uniform(0, (b - a).total_seconds()))
            dq(tq, ip, f"{hexs(40)}.rep.sensorvault-av.example", "TXT")
        # browsing
        t = a
        for _ in range(R.randint(2, 4)):
            t = browse(p, t, R.randint(1, 4))
        # files on fs01 home
        for _ in range(R.randint(1, 4)):
            tf = a + timedelta(seconds=R.uniform(60, (b - a).total_seconds()))
            fpth = R.choice(FS01_HOME[p["user"]])
            fevt("fs01", tf, R.choice([1, 1, 1, 2]), acct(p, tf), ip, fpth)
        # projects on fs02
        if p["dept"] in ("Survey", "GIS", "Engineering", "Management", "Sales"):
            for _ in range(R.randint(1, 6)):
                tf = a + timedelta(seconds=R.uniform(60, (b - a).total_seconds()))
                fpth = R.choice(FS02_FILES)
                op = R.choice([1, 1, 1, 1, 2, 6])
                fevt("fs02", tf, op, acct(p, tf), ip, fpth.rsplit("\\", 1)[0] if op == 6 else fpth,
                     0 if op == 6 else None)
        # terminal server use from the office
        if p["ts"] and R.random() < 0.55:
            tt = a + timedelta(seconds=R.uniform(600, (b - a).total_seconds() - 3600))
            wevt(tt, p["ts"], 4624, acct(p, tt), 10, ip)
            ts_ip = SERVERS[p["ts"]]
            wevt(tt + timedelta(seconds=R.uniform(5, 40)), "FS02", 4624, acct(p, tt), 3, ts_ip)
            for _ in range(R.randint(2, 7)):
                tf = tt + timedelta(seconds=R.uniform(60, 3 * 3600))
                pool = [x for x in FS02_FILES if "\\gis\\" in x] if p["dept"] == "GIS" else FS02_FILES
                fevt("fs02", tf, 1, acct(p, tf), ts_ip, R.choice(pool))
        # scratch
        if p["dept"] in ("GIS", "Engineering", "Survey") and R.random() < 0.3:
            tf = a + timedelta(seconds=R.uniform(60, (b - a).total_seconds()))
            fevt("fs01", tf, R.choice([1, 2, 3]), acct(p, tf), ip, R.choice(SCRATCH))
        # failures
        if R.random() < 0.03:
            wevt(a, "FS01", 4625, acct(p, a), 3, ip, "0xc000006a")
    # IT admins read and edit scripts on some days
    if is_workday(d):
        for adm in ADMINS:
            if R.random() < 0.45:
                ta = d + timedelta(hours=R.uniform(7, 14))
                for s in R.sample(IT_PATHS, R.randint(1, 3)):
                    if "old\\" in s:
                        continue
                    fevt("fs01", ta, R.choice([1, 1, 2]), adm["user"], HOST[adm["host"]]["ip"], s)
                    ta += timedelta(seconds=R.uniform(30, 900))
    # printers: scans written by svc_scan
    if is_workday(d):
        for _ in range(R.randint(4, 12)):
            pr = R.choice(PRINTERS)
            ts_ = d + timedelta(hours=R.uniform(6.5, 15.5))
            wevt(ts_, "FS01", 4624, "svc_scan", 3, pr["ip"])
            fevt("fs01", ts_ + timedelta(seconds=2), 3, "svc_scan", pr["ip"],
                 f"\\\\fs01\\scans\\{pr['name']}\\scan_{ts_:%Y%m%d_%H%M%S}.pdf", R.randint(90_000, 4_000_000))
            dq(ts_, pr["ip"], f"{hexs(8)}-{hexs(4)}-{hexs(4)}-{hexs(12)}.tm.lumenprint.example", "A")
    # nightly backup of fs01 and NAS sync of fs02
    tb = d + timedelta(hours=1, minutes=R.uniform(0, 5))
    wevt(tb, "FS01", 4624, "svc_backup", 3, BKP_IP)
    pool01 = IT_PATHS[:10] + SCRATCH + [f for u in list(FS01_HOME)[:60] for f in FS01_HOME[u][:1]]
    for f in R.sample(pool01, R.randint(40, 70)):
        tb += timedelta(seconds=R.uniform(3, 25))
        fevt("fs01", tb, 1, "svc_backup", BKP_IP, f)
    tn = d + timedelta(hours=2, minutes=R.uniform(0, 4))
    wevt(tn, "FS02", 4624, "svc_nassync", 3, NAS_IP)
    for f in R.sample(FS02_FILES, R.randint(55, 110)):
        tn += timedelta(seconds=R.uniform(2, 14))
        op = R.choice([1, 1, 1, 6])
        fevt("fs02", tn, op, "svc_nassync", NAS_IP, f.rsplit("\\", 1)[0] if op == 6 else f, 0 if op == 6 else None)
    # DCs and servers themselves
    for srv in ("TS01", "TS02", "FS01", "FS02", "SQL01"):
        for _ in range(R.randint(2, 5)):
            wevt(d + timedelta(hours=R.uniform(0, 24)), srv, 4624, "svc_sql" if srv == "SQL01" else "SYSTEM", 5, "-")
    for _ in range(R.randint(60, 120)):
        tq = d + timedelta(hours=R.uniform(0, 24))
        dq(tq, R.choice(list(SERVERS.values())), R.choice(INTERNAL_NAMES + ["time.windows.com", "ntp.uio.no",
                                                                               "ctldl.windowsupdate.com"]))

# ----------------------------------------------------------------------------------------------
# VPN background
# ----------------------------------------------------------------------------------------------
vpn_pool = [f"10.8.0.{i}" for i in range(10, 100)]
vpn_busy = []  # (start, end, vip)
FORCED_VIP = {"10.8.0.37": [], "10.8.0.61": []}


def free_vip(start, end, avoid=()):
    while True:
        v = R.choice(vpn_pool)
        if v in avoid:
            continue
        clash = any(v == bv and not (end <= bs or start >= be) for bs, be, bv in vpn_busy)
        if not clash:
            vpn_busy.append((start, end, v))
            return v


pid_counter = [2210]


def vpn_session(user, src, start, end, vip=None, mfa_denials=0, mfa_gap=(20, 45), bad_pw=0, rdp=None,
                fs_reads=0, person=None):
    pid_counter[0] += R.randint(1, 40)
    pid = pid_counter[0]
    port = R.randint(40000, 65000)
    t_ok = start - timedelta(seconds=R.uniform(1, 3))
    t = t_ok
    denials = []
    for _ in range(mfa_denials):
        t -= timedelta(seconds=R.uniform(*mfa_gap))
        denials.append(t)
    t_auth = t - timedelta(seconds=R.uniform(3, 12))
    tb = t_auth - timedelta(seconds=R.uniform(15, 50) * bad_pw)
    for _ in range(bad_pw):
        vpn.append((tb, pid, f"AUTH user={user} src={src}:{port} result=bad-password"))
        tb += timedelta(seconds=R.uniform(10, 14))
    vpn.append((t_auth, pid, f"AUTH user={user} src={src}:{port} result=password-ok"))
    for td in reversed(denials):
        vpn.append((td, pid, f"MFA user={user} method=push result=denied"))
    vpn.append((t_ok, pid, f"MFA user={user} method=push result=approved"))
    if vip is None:
        vip = free_vip(start, end, avoid=("10.8.0.37", "10.8.0.61", "10.8.0.52"))
    else:
        vpn_busy.append((start, end, vip))
    sid = hexs(6)
    vpn.append((start, pid, f"SESSION-START user={user} src={src}:{port} vip={vip} sid={sid}"))
    bi, bo = R.randint(2_000_000, 90_000_000), R.randint(500_000, 30_000_000)
    vpn.append((end, pid, f"SESSION-END user={user} sid={sid} bytes_in={bi} bytes_out={bo} reason=client-disconnect"))
    return vip


for d in DAYS:
    for p in people:
        if not p["vpn"] or p is INGRID:
            continue
        if (p is VPN_DECOY_FIN and d == DAYS[9]) or (p is VPN_DECOY_ENG and d == DAYS[17]):
            continue
        wfh = is_workday(d) and not in_office(p, d) and R.random() < 0.55
        evening = R.random() < 0.06
        if not (wfh or evening):
            continue
        if wfh:
            s = d + timedelta(hours=R.uniform(6.0, 8.5))
            e = d + timedelta(hours=R.uniform(13.0, 16.0))
        else:
            s = d + timedelta(hours=R.uniform(17.5, 20.5))
            e = s + timedelta(minutes=R.uniform(10, 90))
        src = p["home_ip"]
        if p is COMMERCIAL_VPN_USER and d.day % 3 == 0:
            src = SHIELD_IPS[d.day % 2]
        elif R.random() < 0.08:
            src = rand_in(*R.choice(RESIDENTIAL[4:6])[:2])
        vip = vpn_session(acct(p, s), src, s, e, bad_pw=1 if R.random() < 0.04 else 0)
        if p["ts"] and R.random() < 0.6:
            tr = s + timedelta(seconds=R.uniform(60, 1800))
            wevt(tr, p["ts"], 4624, acct(p, tr), 10, vip)
            wevt(tr + timedelta(seconds=R.uniform(5, 30)), "FS02", 4624, acct(p, tr), 3, SERVERS[p["ts"]])
        if R.random() < 0.5:
            wevt(s + timedelta(seconds=R.uniform(30, 600)), "FS01", 4624, acct(p, s), 3, vip)
            for _ in range(R.randint(1, 3)):
                tf = s + timedelta(seconds=R.uniform(60, (e - s).total_seconds()))
                fevt("fs01", tf, 1, acct(p, tf), vip, R.choice(FS01_HOME[p["user"]]))

# Ingrid's own VPN use: home evenings and a few work-from-home days, never from hosting space
for i, d in enumerate(DAYS):
    if i in (3, 6, 12, 14, 20, 23):
        s = d + timedelta(hours=R.uniform(6.5, 7.5))
        e = d + timedelta(hours=R.uniform(12, 15))
        vip = vpn_session(acct(INGRID, s), INGRID["home_ip"], s, e)
        tr = s + timedelta(seconds=R.uniform(60, 900))
        wevt(tr, "TS02", 4624, acct(INGRID, tr), 10, vip)
        wevt(tr + timedelta(seconds=12), "FS02", 4624, acct(INGRID, tr), 3, TS02_IP)
        for _ in range(R.randint(3, 8)):
            tf = tr + timedelta(seconds=R.uniform(60, 3 * 3600))
            fevt("fs02", tf, 1, acct(INGRID, tf), TS02_IP,
                 R.choice([x for x in FS02_FILES if "\\gis\\" in x or "P-2271" in x]))
    if i in (8, 16):
        s = d + timedelta(hours=R.uniform(18.5, 19.5))
        vpn_session(acct(INGRID, s), INGRID["home_ip"], s, s + timedelta(minutes=R.uniform(15, 40)))
# Ingrid in the office on 19 Feb uses TS02 during the day (her legitimate activity)
d19 = DAYS[17]
ti = d19 + timedelta(hours=9, minutes=14)
wevt(ti, "TS02", 4624, INGRID_NEW, 10, HOST["LT-GIS-04"]["ip"])
wevt(ti + timedelta(seconds=9), "FS02", 4624, INGRID_NEW, 3, TS02_IP)
GIS_FILES = [x for x in FS02_FILES if "\\gis\\" in x]
for _ in range(9):
    tf = ti + timedelta(seconds=R.uniform(60, 5 * 3600))
    fevt("fs02", tf, 1, INGRID_NEW, TS02_IP, R.choice(GIS_FILES))
assert ("LT-GIS-04", d19) in presence and presence[("LT-GIS-04", d19)][1] > ti + timedelta(hours=5)

# decoy: someone else holds 10.8.0.37 on the morning of 11 Feb and 10.8.0.61 on the morning of 19 Feb
fin = VPN_DECOY_FIN
fin["vpn"] = True
if not fin["home_ip"]:
    fin["home_ip"] = rand_in("88.88.0.0", 16)
s = T("2026-02-11 07:12:40")
vpn_session(fin["user"], fin["home_ip"], s, T("2026-02-11 11:48:02"), vip="10.8.0.37")
wevt(T("2026-02-11 07:15:11"), "TS01", 4624, fin["user"], 10, "10.8.0.37")
wevt(T("2026-02-11 07:15:30"), "FS01", 4624, fin["user"], 3, "10.8.0.37")
eng = VPN_DECOY_ENG
eng["vpn"] = True
if not eng["home_ip"]:
    eng["home_ip"] = rand_in("109.247.0.0", 16)
s = T("2026-02-19 06:58:02")
vpn_session(eng["user"], eng["home_ip"], s, T("2026-02-19 14:31:55"), vip="10.8.0.61")
wevt(T("2026-02-19 07:01:47"), "TS02", 4624, eng["user"], 10, "10.8.0.61")
wevt(T("2026-02-19 07:01:59"), "FS02", 4624, eng["user"], 3, TS02_IP)

# ----------------------------------------------------------------------------------------------
# Mail: background journal, the phishing simulation, the real phishing
# ----------------------------------------------------------------------------------------------
mail_seq = [0]


def msgid(t, dom, rng=R):
    return f"<{t:%Y%m%d%H%M%S}.{hexs(10, rng).upper()}@{dom}>"


def rfc_date(t, offset_h=1):
    lt = t + timedelta(hours=offset_h)
    sign = "+" if offset_h >= 0 else "-"
    return lt.strftime("%a, %d %b %Y %H:%M:%S ") + f"{sign}{abs(offset_h):02d}00"


def addr(p, t=None):
    u = acct(p, t) if t else p["user"]
    return f"{p['name']} <{u}@{MAILDOM}>"


def emit_mail(t, frm, to, subject, body, mid, extra=None, offset_h=1, verdict="delivered", src_ip="10.10.5.25",
              score=None):
    hdr = [f"Return-Path: <{re.sub(r'.*<|>.*', '', frm)}>",
           f"Received: from mx01.{MAILDOM} (mx01.{MAILDOM} [10.10.5.25]) by mail01.{MAILDOM}; {rfc_date(t, 1)}",
           f"From: {frm}", f"To: {', '.join(to)}", f"Subject: {subject}", f"Date: {rfc_date(t, offset_h)}",
           f"Message-ID: {mid}", "MIME-Version: 1.0", "Content-Type: text/plain; charset=utf-8",
           "Content-Transfer-Encoding: 8bit"]
    if extra:
        hdr[3:3] = extra
    text = "\n".join(hdr) + "\n\n" + body.strip() + "\n"
    mail_seq[0] += 1
    if verdict != "quarantined":
        mails.append((t, text))
    sc = score if score is not None else round(R.uniform(0.0, 2.5), 1)
    for rc in to:
        mailgw.append({"t": t, "mid": mid, "from": re.sub(r".*<|>.*", "", frm), "rcpt": re.sub(r".*<|>.*", "", rc),
                       "subject": subject, "size": len(text.encode()), "src_ip": src_ip, "score": sc,
                       "verdict": verdict})


VENDORS = [("invoice@kyst-supply.example", "Kystmarin Supply"), ("billing@nautek-sensors.example", "Nautek Sensors"),
           ("noreply@lunde.example", "Lundefrakt"), ("support@caris.example", "CARIS Support"),
           ("news@hydrosurvey-mag.example", "Hydrosurvey Monthly"), ("post@havnevesen.example", "Havnevesenet"),
           ("orders@vessel-parts.example", "Vessel Parts AS"), ("events@nmsc.example", "Nordic Marine Survey Conf")]
TOPICS = ["line plan for {proj}", "processing status {proj}", "client meeting about {proj}",
          "vessel mobilisation {proj}", "QC comments block {n}", "invoice query {proj}", "timesheets week {w}",
          "HSE observation report", "calibration results", "budget review Q1", "office move floor {n}",
          "updated route alignment {proj}", "MBES data delivery {proj}", "crew change schedule"]
BODIES = ["Hi {fn},\n\nPlease see the latest on {topic}. Let me know if anything is unclear before Thursday.\n\nThanks,\n{sn}",
          "Hello {fn},\n\nAs discussed, I have updated the files on the project share. The changes are mostly in the "
          "processing folder.\n\nBest regards\n{sn}",
          "Hei {fn},\n\nKan du se over dette før møtet? Vi må ha et svar til kunden innen fredag.\n\nMvh\n{sn}",
          "{fn},\n\nQuick reminder about {topic}. I have booked the meeting room for 10:00.\n\n{sn}",
          "Dear {fn},\n\nAttached is the summary for {topic}. Numbers are preliminary.\n\nKind regards,\n{sn}"]


for d in DAYS:
    n = R.randint(22, 34) if is_workday(d) else R.randint(3, 7)
    for _ in range(n):
        t = d + timedelta(hours=R.uniform(5.5, 17.5) if is_workday(d) else R.uniform(8, 20))
        kind = R.random()
        to_p = R.choice(people)
        if kind < 0.62:
            fr = R.choice(people)
            if fr is to_p:
                continue
            topic = R.choice(TOPICS).format(proj=R.choice(PROJECTS), n=R.randint(1, 30), w=t.isocalendar()[1])
            body = R.choice(BODIES).format(fn=to_p["first"], sn=fr["first"], topic=topic)
            cc = [addr(x, t) for x in R.sample(people, R.randint(0, 2)) if x is not to_p and x is not fr]
            emit_mail(t, addr(fr, t), [addr(to_p, t)] + cc, ("RE: " if R.random() < 0.4 else "") +
                      topic[0].upper() + topic[1:], body, msgid(t, MAILDOM))
        elif kind < 0.85:
            em, nm = R.choice(VENDORS)
            subj = R.choice([f"Invoice {R.randint(10000, 99999)} from {nm}", f"{nm} newsletter February",
                             f"Order confirmation {R.randint(100000, 999999)}", f"Your support case {R.randint(1000, 9999)}"])
            body = f"Dear customer,\n\n{subj}. Please find the details in our portal.\n\n{nm}"
            emit_mail(t, f"{nm} <{em}>", [addr(to_p, t)], subj, body, msgid(t, em.split("@")[1]), offset_h=0,
                      src_ip=vendor_ip())
        else:
            subj = R.choice(["Scanned document from PRN-3A", "Backup job report: OK", "Planned maintenance Saturday",
                             "Your password expires in 7 days", "Room booking confirmed", "Canteen menu week " +
                             str(t.isocalendar()[1])])
            body = f"This is an automated message.\n\n{subj}.\n\nNordvik Hydrographics IT"
            emit_mail(t, f"Nordvik IT <noreply@{MAILDOM}>", [addr(to_p, t)], subj, body, msgid(t, MAILDOM))

# phishing simulation on 4 Feb (IT security awareness)
SIM_T = T("2026-02-04 07:30:00")
sim_targets = R.sample([p for p in people if p is not INGRID and p is not MATS and p not in ADMINS], 40)
sim_tokens = {}
for i, p in enumerate(sim_targets):
    t = SIM_T + timedelta(seconds=i * 7 + R.uniform(0, 5))
    tok = hexs(10)
    sim_tokens[p["user"]] = tok
    body = (f"Hello {p['first']},\n\nWe have updated the holiday and flexitime policy for 2026. All employees must "
            f"read and acknowledge the new policy by Friday.\n\nRead the policy here:\nhttps://learnphishguard.test/c/{tok}"
            f"\n\nHR\nNordvik Hydrographics")
    emit_mail(t, f"HR Nordvik <hr-noreply@{MAILDOM}>", [addr(p, t)], "Updated holiday policy 2026 - please acknowledge",
              body, msgid(t, "send.learnphishguard.test"), extra=["X-PhishGuard-Campaign: NVH-2026-Q1-02"], offset_h=0,
              verdict="allowlisted", src_ip=SIM_IP, score=0.0)
sim_clickers = R.sample(sim_targets, 13)
for i, p in enumerate(sim_clickers):
    h = HOST[p["host"]]
    t = SIM_T + timedelta(minutes=R.uniform(10, 300))
    tok = sim_tokens[p["user"]]
    px, ip, us = ("proxy-01", ip_of(h, t), p["user"]) if h["kind"] == "desktop" else ("proxy-02", ip_of(h, t), "-")
    proxy_line(px, t, ip, us, "GET", f"https://learnphishguard.test/c/{tok}", 200, 18432, "text/html")
    if i < 5:
        proxy_line(px, t + timedelta(seconds=R.uniform(20, 90)), ip, us, "POST",
                   f"https://learnphishguard.test/c/{tok}/submit", 302, 512, "text/html")
        proxy_line(px, t + timedelta(seconds=R.uniform(91, 95)), ip, us, "GET",
                   f"https://learnphishguard.test/c/{tok}/oops", 200, 30211, "text/html")

# quarantined lure on 9 Feb (never delivered)
Q_T = T("2026-02-09 06:41:10")
for p in R.sample(people, 6):
    t = Q_T + timedelta(seconds=R.uniform(0, 30))
    mid = msgid(t, "secure-docs-nordvik.example")
    mailgw.append({"t": t, "mid": mid, "from": "docs@secure-docs-nordvik.example", "rcpt": f"{p['user']}@{MAILDOM}",
                   "subject": "Shared document: Q1 survey invoices", "size": 6120, "src_ip": "198.51.100.205",
                   "score": 9.4, "verdict": "quarantined"})

# the real campaign on 11 Feb
PH_T = T("2026-02-11 08:05:12")
ph_targets = [MATS, INGRID] + R.sample([p for p in people if p not in (MATS, INGRID) and p not in ADMINS
                                         and p["kind"] == "desktop"], 7)
R.shuffle(ph_targets)
ph = {}
for i, p in enumerate(ph_targets):
    t = PH_T + timedelta(seconds=i * 3 + R.uniform(0, 2))
    tok = hexs(8)
    mid = f"<{t:%Y%m%d%H%M%S}.{hexs(6).upper()}@mx.nordvik-email.example>"
    ph[p["user"]] = {"tok": tok, "mid": mid, "t": t}
    body = (f"Dear {p['name']},\n\nYour mailbox has reached 98% of its storage quota (49.1 GB of 50 GB). To avoid "
            f"suspension of incoming mail, verify your account within 24 hours:\n\n"
            f"https://portal.nordvik-email.example/owa/?t={tok}\n\nIf you do not verify, new messages will be "
            f"rejected.\n\nIT Servicedesk\nNordvik Hydrographics")
    emit_mail(t, f"Nordvik IT Servicedesk <servicedesk@nordvik-email.example>", [addr(p, t)],
              "[Action required] Mailbox storage 98% full - verify to avoid suspension", body, mid, offset_h=-5,
              src_ip="192.0.2.4", score=3.1)
PH_URL = "https://portal.nordvik-email.example/owa/"
# clicks: Mats (desktop, proxy-01) submits; Ingrid (laptop on Wi-Fi, proxy-02) submits; three others only look
clickers = [MATS, INGRID] + [p for p in ph_targets if p not in (MATS, INGRID)][:3]
click_t = {MATS["user"]: T("2026-02-11 08:39:51"), INGRID["user"]: T("2026-02-11 09:49:20")}
for p in clickers:
    h = HOST[p["host"]]
    t = click_t.get(p["user"], PH_T + timedelta(minutes=R.uniform(15, 200)))
    tok = ph[p["user"]]["tok"]
    if h["kind"] == "desktop":
        px, ip, us = "proxy-01", ip_of(h, t), p["user"]
    else:
        px, ip, us = "proxy-02", ip_of(h, t), "-"
    proxy_line(px, t, ip, us, "GET", f"{PH_URL}?t={tok}", 200, 41872, "text/html")
    proxy_line(px, t + timedelta(seconds=1.2), ip, us, "GET", "https://portal.nordvik-email.example/owa/res/owa.css",
               200, 18233, "text/css")
    if p in (MATS, INGRID):
        tp = t + timedelta(seconds=R.uniform(70, 160) if p is MATS else R.uniform(400, 520))
        proxy_line(px, tp, ip, us, "POST", f"https://portal.nordvik-email.example/owa/auth.owa?t={tok}", 302, 377,
                   "text/html")
        proxy_line(px, tp + timedelta(seconds=0.9), ip, us, "GET", "https://outlook.office365.com/owa/", 200, 52110,
                   "text/html")
        dq(tp - timedelta(seconds=60), ip, "portal.nordvik-email.example", "A")
GROUND_PHISH_MID = ph["isolberg"]["mid"]

# Mats reports, password reset
MATS_RESET = T("2026-02-11 10:42:15")
adaudit.append({"t": MATS_RESET, "event": 4724, "actor": "kbrekke", "target": "modegard",
                "attribute": "unicodePwd", "old": "", "new": "(reset)"})

# ----------------------------------------------------------------------------------------------
# The intrusion
# ----------------------------------------------------------------------------------------------
attacker_reads_fs02 = set()


def attacker_fs02_read(t, user, path, status=0, op=1):
    fevt("fs02", t, op, user, TS02_IP, path, status=status)
    if op == 1 and status == 0:
        attacker_reads_fs02.add(path)


P2291 = [x for x in FS02_FILES if "P-2291" in x]
P2304 = [x for x in FS02_FILES if "P-2304" in x]
P2310C = [x for x in FS02_FILES if "P-2310" in x and "01_Contract" in x]

# 11 Feb: attempts on Mats (password already reset), then MFA fatigue on Ingrid from X1
tA = T("2026-02-11 21:52:10")
for k in range(3):
    vpn.append((tA + timedelta(seconds=k * 41), 4120, f"AUTH user=modegard src={X1}:{50110 + k} result=bad-password"))
S1_START, S1_END = T("2026-02-11 22:14:38"), T("2026-02-11 23:03:10")
vpn_session("isolberg", X1, S1_START, S1_END, vip="10.8.0.37", mfa_denials=6, mfa_gap=(35, 60))
wevt(T("2026-02-11 22:16:02"), "TS02", 4624, "isolberg", 10, "10.8.0.37")
wevt(T("2026-02-11 22:16:20"), "FS01", 4624, "isolberg", 3, TS02_IP)
t = T("2026-02-11 22:24:40")
for s in ["map_drives.ps1", "printer_deploy.ps1", "nas_sync.ps1", "nas_sync.cred", "backup_rotate.ps1"]:
    fevt("fs01", t, 6, "isolberg", TS02_IP, "\\\\fs01\\it$\\scripts", 0)
    fevt("fs01", t + timedelta(seconds=3), 1, "isolberg", TS02_IP, f"\\\\fs01\\it$\\scripts\\{s}",
         status=1 if s == "nas_sync.cred" else 0)
    t += timedelta(seconds=R.uniform(40, 120))
fevt("fs01", t, 6, "isolberg", TS02_IP, "\\\\fs01\\it$\\scripts\\old", 0)
for s in ["old\\backup_rotate_2019.ps1", "old\\nas_sync_v1.ps1", "old\\inventory.vbs"]:
    t += timedelta(seconds=R.uniform(30, 90))
    fevt("fs01", t, 1, "isolberg", TS02_IP, f"\\\\fs01\\it$\\scripts\\{s}")
PW_FILE = "\\\\fs01\\it$\\scripts\\old\\nas_sync_v1.ps1"
tS = T("2026-02-11 22:47:55")
wevt(tS - timedelta(seconds=20), "FS02", 4625, "svc_backup", 3, TS02_IP, "0xc000006a")
wevt(tS, "FS02", 4624, "svc_nassync", 3, TS02_IP)
t = tS + timedelta(seconds=10)
fevt("fs02", t, 6, "svc_nassync", TS02_IP, "\\\\fs02\\projects", 0)
for pth in R.sample([x for x in P2291 if "01_Contract" in x or "06_Reports" in x], 5):
    t += timedelta(seconds=R.uniform(20, 70))
    attacker_fs02_read(t, "svc_nassync", pth)
s1_files = set(attacker_reads_fs02)

# 15 Feb: X3, short recon session as svc_nassync
S2_START, S2_END = T("2026-02-15 20:32:06"), T("2026-02-15 20:51:44")
vpn_session("isolberg", X3, S2_START, S2_END, vip="10.8.0.52", mfa_denials=2, mfa_gap=(25, 40))
wevt(T("2026-02-15 20:33:30"), "TS02", 4624, "isolberg", 10, "10.8.0.52")
wevt(T("2026-02-15 20:36:12"), "FS02", 4624, "svc_nassync", 3, TS02_IP)
t = T("2026-02-15 20:36:20")
for proj in ("P-2291 Skarv Survey", "P-2304 Tern Ridge Cable Route", "P-2310 Karmøy Wind Array"):
    fevt("fs02", t, 6, "svc_nassync", TS02_IP, f"\\\\fs02\\projects\\{proj}", 0)
    t += timedelta(seconds=R.uniform(5, 20))
s2_pick = R.sample(P2291, 7) + R.sample(P2304, 5)
for pth in s2_pick:
    t += timedelta(seconds=R.uniform(15, 60))
    attacker_fs02_read(t, "svc_nassync", pth)
for pth in P2310C[:2]:
    t += timedelta(seconds=R.uniform(10, 30))
    attacker_fs02_read(t, "svc_nassync", pth, status=1)

# 19 Feb: X2, main theft
for k in range(2):
    vpn.append((T("2026-02-19 21:01:02") + timedelta(seconds=k * 37), 4402,
                f"AUTH user=modegard src={X2}:{51200 + k} result=bad-password"))
S3_START, S3_END = T("2026-02-19 21:03:18"), T("2026-02-19 23:20:44")
vpn_session(INGRID_NEW, X2, S3_START, S3_END, vip="10.8.0.61", mfa_denials=4, mfa_gap=(30, 50))
wevt(T("2026-02-19 21:05:30"), "TS02", 4624, INGRID_NEW, 10, "10.8.0.61")
wevt(T("2026-02-19 21:06:02"), "FS02", 4624, INGRID_NEW, 3, TS02_IP)
t = T("2026-02-19 21:06:40")
s3_gis = R.sample(GIS_FILES, 6)
for pth in s3_gis:
    t += timedelta(seconds=R.uniform(15, 50))
    attacker_fs02_read(t, INGRID_NEW, pth)
wevt(T("2026-02-19 21:10:12"), "FS02", 4624, "svc_nassync", 3, TS02_IP)
t = T("2026-02-19 21:10:30")
big = [x for x in P2291 + P2304 if any(k in x for k in ("03_Raw", "04_Processed", "05_GIS", "06_Reports",
                                                         "01_Contract"))]
s3_pick = R.sample(big, min(len(big), 140))
s3_pick += R.sample(sorted(s1_files), 3) + R.sample(s2_pick, 6)
for pth in s3_pick:
    if R.random() < 0.15:
        fevt("fs02", t, 6, "svc_nassync", TS02_IP, pth.rsplit("\\", 1)[0], 0)
    t += timedelta(seconds=R.uniform(12, 30))
    attacker_fs02_read(t, "svc_nassync", pth)
    if R.random() < 0.06:
        t += timedelta(seconds=R.uniform(5, 15))
        attacker_fs02_read(t, "svc_nassync", pth)
for pth in P2310C[:4]:
    t += timedelta(seconds=R.uniform(10, 30))
    attacker_fs02_read(t, "svc_nassync", pth, status=1)
ARCHIVE = "\\\\fs01\\scratch\\gis\\tmp\\upd_cache.7z"
ARCHIVE_SIZE = 211_457
tw = T("2026-02-19 22:36:05")
wevt(tw - timedelta(seconds=8), "FS01", 4624, "svc_nassync", 3, TS02_IP)
fevt("fs01", tw, 3, "svc_nassync", TS02_IP, ARCHIVE, 0)
left = ARCHIVE_SIZE
while left > 0:
    n = min(left, R.randint(16_000, 40_000))
    tw += timedelta(seconds=R.uniform(8, 25))
    fevt("fs01", tw, 2, "svc_nassync", TS02_IP, ARCHIVE, n)
    left -= n
# a decoy archive written by a GIS user in daytime
fevt("fs01", T("2026-02-18 10:14:09"), 3, LARS["user"], HOST["WS-GIS-07"]["ip"], "\\\\fs01\\scratch\\gis\\tmp\\tiles_export.7z", 0)
fevt("fs01", T("2026-02-18 10:15:41"), 2, LARS["user"], HOST["WS-GIS-07"]["ip"], "\\\\fs01\\scratch\\gis\\tmp\\tiles_export.7z", 3_118_002)
# to the staging workstation (not in SIEM: workstations do not forward events)
GIS07_IP = GIS07_NEW_IP
tr = T("2026-02-19 22:55:12")
wevt(tr - timedelta(seconds=3), "FS01", 4624, "svc_nassync", 3, GIS07_IP)
fevt("fs01", tr, 1, "svc_nassync", GIS07_IP, ARCHIVE, ARCHIVE_SIZE)

# ----------------------------------------------------------------------------------------------
# DNS tunnel
# ----------------------------------------------------------------------------------------------
TR = random.Random(77)
TR_COPY = random.Random(78)
archive = bytearray(TR.randbytes(ARCHIVE_SIZE))
archive[:6] = b"7z\xbc\xaf\x27\x1c"
chunks = []
off = 0
while off < ARCHIVE_SIZE:
    n = TR.randint(18, 35)
    chunks.append(bytes(archive[off:off + n]))
    off += n
D1, D2 = "cdn-telemetry-sync.example", "img-cache-relay.example"
BLOCK = {("ns1", D1): T("2026-02-20 08:12:05"), ("ns2", D1): T("2026-02-20 08:12:41"),
         ("ns1", D2): T("2026-02-20 10:47:03"), ("ns2", D2): T("2026-02-20 10:47:38")}
TSID = "a7f3"


def qn(seq, dom):
    return f"{base64.b32encode(chunks[seq]).decode().rstrip('=').lower()}.{seq:x}.{TSID}.{dom}"


TQ = []


def tunnel_q(t, res, seq, dom):
    blocked = t >= BLOCK[(res, dom)]
    TQ.append((t, res, seq, dom, blocked))
    dns.append({"t": t, "res": res, "client": GIS07_IP, "port": TR.randint(49152, 65500), "qname": qn(seq, dom),
                "qtype": "TXT", "rpz": blocked})
    return not blocked


delivered = set()
t = T("2026-02-19 22:58:03")
seq, dom = 0, D1
fail_cycles = 0
dead = False
switched = False
while seq < len(chunks) and not dead:
    ok = False
    for i, res in enumerate(("ns1", "ns1", "ns2")):
        tq = t + timedelta(seconds=i * 2.0 + TR.uniform(0, 0.3))
        if tunnel_q(tq, res, seq, dom):
            ok = True
            break
    if ok:
        delivered.add(seq)
        if TR.random() < 0.04:
            tq2 = tq + timedelta(seconds=TR.uniform(0.7, 1.4))
            if tunnel_q(tq2, "ns2", seq, dom):
                pass
        seq += 1
        fail_cycles = 0
        t = tq + timedelta(seconds=TR.uniform(4.5, 11.5))
        if TR.random() < 0.002:
            t += timedelta(minutes=TR.uniform(3, 12))
    else:
        fail_cycles += 1
        t = tq + timedelta(seconds=60 * fail_cycles + TR.uniform(0, 5))
        if not switched and fail_cycles >= 3:
            dom, switched, fail_cycles = D2, True, 0
            continue
        if switched and fail_cycles >= 3:
            dom = D1 if dom == D2 else D2
        if fail_cycles >= 8:
            dead = True
TUNNEL_END = t
DELIVERED_BYTES = sum(len(chunks[s]) for s in delivered)
assert delivered == set(range(len(delivered))), "delivered chunks are not contiguous"
assert len(delivered) < len(chunks)

# ----------------------------------------------------------------------------------------------
# Directory, HR, assets, tickets, chat, configs, intel
# ----------------------------------------------------------------------------------------------
adaudit.append({"t": RENAME_T, "event": 4781, "actor": "kbrekke", "target": "isolberg",
                "attribute": "sAMAccountName", "old": "isolberg", "new": INGRID_NEW})
adaudit.append({"t": RENAME_T + timedelta(seconds=4), "event": 5136, "actor": "kbrekke", "target": INGRID_NEW,
                "attribute": "displayName", "old": "Ingrid Solberg", "new": "Ingrid Haugland"})
adaudit.append({"t": RENAME_T + timedelta(seconds=6), "event": 5136, "actor": "kbrekke", "target": INGRID_NEW,
                "attribute": "mail", "old": f"isolberg@{MAILDOM}", "new": f"{INGRID_NEW}@{MAILDOM}"})
for _ in range(40):
    p = R.choice(people)
    tt = rand_time(R.choice(DAYS), 7, 15)
    ev = R.choice([(4724, "unicodePwd", "", "(reset)"), (4728, "member", "", "GG-Project-" + R.choice(PROJECTS)[:6]),
                   (5136, "telephoneNumber", f"+47 9{R.randint(1000000, 9999999)}", f"+47 4{R.randint(1000000, 9999999)}"),
                   (5136, "title", "", p["title"])])
    adaudit.append({"t": tt, "event": ev[0], "actor": R.choice(["kbrekke", "slund"]), "target": p["user"],
                    "attribute": ev[1], "old": ev[2], "new": ev[3]})
adaudit.append({"t": OTHER_RENAME_T, "event": 4781, "actor": "slund", "target": OTHER_RENAMED["user"],
                "attribute": "sAMAccountName", "old": OTHER_RENAMED["user"], "new": OTHER_NEW})
OTHER_RENAMED["user_final"] = OTHER_NEW

ldif = []
for p in sorted(people, key=lambda x: x["rid"]):
    u = INGRID_NEW if p is INGRID else p.get("user_final", p["user"])
    disp = "Ingrid Haugland" if p is INGRID else p["name"]
    ldif.append(f"dn: CN={disp},OU={p['dept']},OU=Staff,DC=nvh,DC=local")
    ldif.append("objectClass: user")
    ldif.append(f"cn: {disp}")
    ldif.append(f"displayName: {disp}")
    ldif.append(f"sAMAccountName: {u}")
    ldif.append(f"userPrincipalName: {u}@nvh.local")
    ldif.append(f"mail: {u}@{MAILDOM}")
    ldif.append(f"proxyAddresses: SMTP:{u}@{MAILDOM}")
    if p is INGRID:
        ldif.append(f"proxyAddresses: smtp:isolberg@{MAILDOM}")
    ldif.append(f"department: {p['dept']}")
    ldif.append(f"title: {p['title']}")
    ldif.append(f"employeeID: {p['emp']}")
    ldif.append(f"objectSid:: {base64.b64encode(SID[p['user']]).decode()}")
    ldif.append(f"whenCreated: 20{R.randint(15, 24)}0{R.randint(1, 9)}1{R.randint(0, 9)}0{R.randint(7, 9)}1233.0Z")
    ldif.append("userAccountControl: 512")
    ldif.append("")
for s in SVC:
    ldif.append(f"dn: CN={s['name']},OU=Service Accounts,DC=nvh,DC=local")
    ldif.append("objectClass: user")
    ldif.append(f"cn: {s['name']}")
    ldif.append(f"sAMAccountName: {s['user']}")
    ldif.append(f"description: {s['name']} (do not use interactively)")
    ldif.append(f"objectSid:: {base64.b64encode(SID[s['user']]).decode()}")
    ldif.append("userAccountControl: 66048")
    ldif.append("")
write("directory/ad_users_20260301.ldif", "# Export of OU=Staff and OU=Service Accounts, taken 2026-03-01 06:00 UTC\n"
      "version: 1\n\n" + "\n".join(ldif))
buf = io.StringIO()
cw = csv.writer(buf)
cw.writerow(["time_utc", "event_id", "actor", "target_account", "attribute", "old_value", "new_value"])
for a in sorted(adaudit, key=lambda x: x["t"]):
    cw.writerow([a["t"].strftime("%Y-%m-%d %H:%M:%S"), a["event"], a["actor"], a["target"], a["attribute"], a["old"],
                 a["new"]])
write("directory/ad_change_audit.csv", buf.getvalue())

buf = io.StringIO()
cw = csv.writer(buf)
cw.writerow(["employee_id", "full_name", "department", "title", "office", "start_date"])
for p in people:
    nm = "Ingrid Haugland" if p is INGRID else p["name"]
    cw.writerow([p["emp"], nm, p["dept"], p["title"], "Bergen" if p["dept"] != "Fleet" else "Bergen (vessels)",
                 f"20{R.randint(12, 25)}-{R.randint(1, 12):02d}-01"])
write("hr/people.csv", buf.getvalue())

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Assets"
ws.append(["Hostname", "Type", "MAC", "Assigned to (employee id)", "Location", "OS", "Notes"])
for h in sorted(hosts, key=lambda x: x["name"]):
    note = ""
    if h["name"] == "WS-GIS-07":
        note = "Re-imaged 2026-02-19 (HD-4630)"
    ws.append([h["name"], "Laptop" if h["kind"] == "laptop" else "Desktop", h["mac"], h["owner"]["emp"],
               f"Bergen floor {h['floor']}", "Windows 11 23H2", note])
for name, ip in sorted(SERVERS.items()):
    ws.append([name, "Server", "", "", "Bergen server room", "Windows Server 2022" if name in
               ("DC01", "DC02", "FS01", "FS02", "TS01", "TS02", "SQL01", "BKP01") else "Linux", f"IP {ip}"])
for pr in PRINTERS:
    ws.append([pr["name"], "Printer", pr["mac"], "", "Bergen", "", f"IP {pr['ip']}"])
save_xlsx(wb, "assets/asset_register.xlsx")

# tickets
TKT = []


def ticket(t_utc, requester, cat, summary, desc, notes, status="Closed"):
    TKT.append((t_utc, requester, cat, summary, desc, notes, status))


ticket(T("2026-02-11 09:31:00"), MATS, "Security / Suspicious email", "Entered password on mailbox quota page",
       "I got an email saying my mailbox was full and clicked the link. It asked for my password and I typed it in "
       "before I noticed the address looked wrong. Sorry!",
       [(T("2026-02-11 10:42:15"), "kbrekke", "Password reset for modegard, sessions revoked, MFA re-registered. "
                                              "Blocked sender domain nordvik-email.example on the gateway."),
        (T("2026-02-11 10:55:00"), "kbrekke", "Searched mailgw for the campaign; 9 recipients. Sent warning to all staff.")])
ticket(T("2026-02-12 07:48:00"), INGRID, "Accounts / MFA", "Lots of MFA prompts last night",
       "My phone kept asking me to approve a VPN login last night, around 23:00. I was trying to dismiss them and I "
       "think I may have pressed approve on one. Is that a problem?",
       [(T("2026-02-12 08:20:00"), "slund", "Probably the VPN client retrying on her laptop. Advised to deny prompts "
                                             "she did not start herself. Closed.")])
ticket(T("2026-02-13 08:02:00"), INGRID, "Accounts / Name change", "Name change after marriage",
       "Please change my name from Ingrid Solberg to Ingrid Haugland in all systems, including my user name and e-mail.",
       [(RENAME_T, "kbrekke", "Account renamed to ihaugland, mail address changed, old address kept as alias.")])
ticket(T("2026-02-19 13:10:00"), LARS, "Hardware / Workstation", "Re-image WS-GIS-07",
       "My workstation is very slow after the last GIS update. Can you re-install it? I will be on leave from tomorrow "
       "until 2 March so you can keep it as long as you need.",
       [(T("2026-02-19 15:31:00"), "kbrekke", "Re-imaged with the standard GIS build, left powered on for updates."),
        (T("2026-02-19 15:52:00"), "kbrekke", "Machine is back on the network (new DHCP lease).")])
ticket(T("2026-02-20 10:20:00"), HENRIK, "Network", "Port in floor 4 meeting room disabled?",
       "I am travelling until Monday, but my colleague says the dock I use in the floor 4 room has been disabled. "
       "Was that on purpose?",
       [(T("2026-02-20 10:41:00"), "kbrekke", "Port disabled during the DNS investigation. Will re-enable on Monday.")],
       status="Open")
ticket(T("2026-02-05 08:14:00"), COMMERCIAL_VPN_USER, "Network / VPN", "VPN from hotel",
       "The company VPN will not connect from the hotel Wi-Fi in Stavanger unless I first turn on my ShieldTunnel "
       "VPN app. Is that allowed?", [(T("2026-02-05 09:01:00"), "slund", "Allowed for now. Closed.")])
for p in R.sample(sim_targets, 9):
    tt = SIM_T + timedelta(minutes=R.uniform(20, 900))
    ticket(tt, p, "Security / Suspicious email", "Suspicious mail about holiday policy",
           "I received an email about a new holiday policy with a link to an external site. Looks like phishing?",
           [(tt + timedelta(minutes=30), "slund", "Thanks for reporting! This was a phishing simulation. Closed.")])
for p in R.sample([x for x in ph_targets if x not in (MATS, INGRID)], 3):
    tt = PH_T + timedelta(minutes=R.uniform(40, 200))
    ticket(tt, p, "Security / Suspicious email", "Mailbox full warning looks odd",
           "Got a message saying my mailbox is 98% full and I must verify. I did not click. Real?",
           [(tt + timedelta(minutes=50), "kbrekke", "Phishing, thanks. Campaign blocked. Closed.")])
BG_T = [("Printing", "Printer on floor 3 jams", "Paper jam every second page on PRN-3B."),
        ("Software", "Need QGIS plugin installed", "Please install the profile tool plugin."),
        ("Accounts", "Forgot password", "Locked out after holiday."),
        ("Network / VPN", "VPN drops every hour", "The VPN disconnects about once an hour from home."),
        ("Hardware", "Docking station not charging", "My laptop does not charge on the dock."),
        ("Email", "Shared mailbox missing", "I can no longer see the projects mailbox in Outlook."),
        ("Access", "Access to project share", "Please give me access to the {proj} folder."),
        ("Software", "Licence for CARIS", "CARIS says the licence server cannot be reached."),
        ("Hardware", "New monitor", "Second monitor request."),
        ("Phone", "Teams phone not ringing", "Calls go straight to voicemail.")]
for i in range(230):
    p = R.choice(people)
    d = R.choice([x for x in DAYS if is_workday(x)])
    tt = d + timedelta(hours=R.uniform(6, 15))
    cat, summ, desc = R.choice(BG_T)
    desc = desc.format(proj=R.choice(PROJECTS))
    adm = R.choice(["kbrekke", "slund"])
    ticket(tt, p, cat, summ, desc, [(tt + timedelta(minutes=R.uniform(10, 600)), adm,
                                     R.choice(["Fixed.", "Done, please test.", "Ordered.", "Granted.",
                                               "Could not reproduce, closed.", "Reset done."]))])
TKT.sort(key=lambda x: x[0])
for i, (tt, rq, cat, summ, desc, notes, status) in enumerate(TKT):
    num = 4300 + i * 2 + (1 if i % 3 == 0 else 0)
    lt = tt + OSLO
    u = acct(rq, tt)
    nm = "Ingrid Haugland" if (rq is INGRID and tt >= RENAME_T) else rq["name"]
    lines = [f"Ticket: HD-{num}", f"Opened: {lt:%Y-%m-%d %H:%M}", f"Requester: {nm} ({u})", f"Category: {cat}",
             f"Status: {status}", f"Summary: {summ}", "", "Description:", desc, "", "Work notes:"]
    for nt, who, txt in notes:
        lines.append(f"{nt + OSLO:%Y-%m-%d %H:%M} [{who}] {txt}")
    write(f"helpdesk/HD-{num}.txt", "\n".join(lines) + "\n")

chat = [
    ("2026-02-20 07:47:10", "Silje Lund", "NDR alert NVH-NDR-2291: very high volume of TXT lookups from 10.20.4.53 to cdn-telemetry-sync.example, started last night"),
    ("2026-02-20 07:49:02", "Kjetil Brekke", "Long random-looking labels. Smells like a tunnel."),
    ("2026-02-20 07:52:40", "Kjetil Brekke", "DHCP dashboard says 10.20.4.53 is LT-SALES-22 (Henrik's laptop), last seen Wednesday"),
    ("2026-02-20 07:58:13", "Silje Lund", "Henrik is in Aberdeen this week though"),
    ("2026-02-20 08:12:05", "Kjetil Brekke", "Added cdn-telemetry-sync.example to the RPZ on ns1. ns2 will get it on the next IXFR."),
    ("2026-02-20 08:30:44", "Silje Lund", "Lookups for that domain now get NXDOMAIN. Looks contained."),
    ("2026-02-20 09:05:21", "Kjetil Brekke", "Disabled the switch port for the floor 4 meeting room dock anyway."),
    ("2026-02-20 09:40:00", "Silje Lund", "Opened case with the NDR vendor for a full pcap, they keep 24h only."),
    ("2026-02-20 12:15:31", "Kjetil Brekke", "Threat feed RPZ updated this morning too, nothing else flagged on the NDR since."),
    ("2026-02-20 12:16:02", "Silje Lund", "OK. Escalating to external IR for a proper look. Collecting logs."),
]
lines = ["# Export of channel #it-security, 20 Feb 2026", "# times shown in the exporting user's time zone (Europe/Oslo)", ""]
for ts_, who, txt in chat:
    lines.append(f"[{T(ts_) + OSLO:%Y-%m-%d %H:%M}] {who}: {txt}")
write("chat/it-security-2026-02-20.txt", "\n".join(lines) + "\n")
lines = ["# Export of channel #general (excerpt), 9-20 Feb 2026", "# times shown in Europe/Oslo", ""]
for d in DAYS[7:19]:
    for _ in range(R.randint(2, 6)):
        p = R.choice(people)
        lines.append(f"[{d + timedelta(hours=R.uniform(7, 16)) + OSLO:%Y-%m-%d %H:%M}] {p['name']}: " +
                     R.choice(["Cake in the canteen!", "Anyone seen the spare MBES cable?", "Fire drill at 11",
                               "Vessel Kvitøy back in port tomorrow", "Who has the projector remote?",
                               "Reminder: timesheets by Friday", "Parking garage closed Thursday"]))
lines.sort()
write("chat/general-excerpt.txt", "\n".join(lines) + "\n")

# configs
write("config/vpngw01/vpnd.conf", "# vpnd configuration (vpngw01)\nlisten = 0.0.0.0:443\nauth = ldap://dc01.nvh.local\n"
      "mfa = push\nmfa_timeout = 30\npool = 10.8.0.10-10.8.0.99\nlog = syslog\nlog_facility = local3\n"
      "idle_timeout = 3600\n")
write("config/vpngw01/timezone", "Europe/Oslo\n")
write("config/vpngw01/rsyslog.conf", "$ActionFileDefaultTemplate RSYSLOG_TraditionalFileFormat\nlocal3.* /var/log/vpnd.log\n")
for hst in ("dhcp01", "ns1", "ns2", "proxy-01", "proxy-02"):
    write(f"config/{hst}/timezone", "Etc/UTC\n")
write("config/dhcp01/dhcpd.conf", "default-lease-time 28800;\nmax-lease-time 28800;\nauthoritative;\n"
      "subnet 10.20.4.0 netmask 255.255.255.0 {\n  range 10.20.4.50 10.20.4.99;\n  option routers 10.20.4.1;\n}\n"
      "subnet 10.30.0.0 netmask 255.255.252.0 {\n  range 10.30.0.10 10.30.3.250;\n  option routers 10.30.0.1;\n}\n"
      "# floors 2, 3 and 5 are defined the same way; static-ish addresses .10-.49 come from long-standing leases\n")
write("config/ns1/named.conf.logging", "logging {\n  channel query_log {\n    file \"/var/log/named/query.log\" "
      "versions 30 size 200m;\n    print-time yes;\n    print-category yes;\n    print-severity yes;\n  };\n"
      "  category queries { query_log; };\n  category rpz { query_log; };\n};\n"
      "response-policy { zone \"rpz.nvh.local\"; zone \"feed.rpz.threatfeed.example\"; };\n")
write("config/ns2/resolver.conf", "server:\n  interface: 10.10.0.54\n  log-format: json\n"
      "  log-path: /var/log/dns/dnslog-%Y-%m-%d.jsonl\n  rpz-zones: rpz.nvh.local, feed.rpz.threatfeed.example\n")
write("config/ns1/rpz.nvh.local.zone", "$TTL 60\n@ SOA ns1.nvh.local. hostmaster.nvh.local. 2026022001 3600 600 86400 60\n"
      "@ NS ns1.nvh.local.\n; local blocks\nbad-updates.example CNAME .\n*.bad-updates.example CNAME .\n"
      "cdn-telemetry-sync.example CNAME .\n*.cdn-telemetry-sync.example CNAME .\n")
write("config/proxy-01/squid.conf.excerpt", "http_port 3128 ssl-bump\nauth_param negotiate program /usr/lib/squid/negotiate_kerberos_auth\n"
      "acl authenticated proxy_auth REQUIRED\nlogformat squid %ts.%03tu %6tr %>a %Ss/%03>Hs %<st %rm %ru %[un %Sh/%<a %mt\n")
write("config/proxy-02/squid.conf.excerpt", "# guest and laptop Wi-Fi, transparent interception, no authentication\n"
      "http_port 3129 intercept\nhttps_port 3130 intercept ssl-bump\n"
      "logformat squid %ts.%03tu %6tr %>a %Ss/%03>Hs %<st %rm %ru %[un %Sh/%<a %mt\n")
write("config/fs02/smbauditd-CHANGES.txt",
      "smbauditd changes\n=================\n\n2.0.0 (2026-01-30)\n"
      "  * Each record now carries the SMB session id (unsigned 32-bit, little-endian), written directly after the\n"
      "    client address. The file header version field is 2.\n  * Faster rotation.\n\n"
      "1.4.2 (2025-06-11)\n  * Fix: paths longer than 260 characters were truncated.\n")
write("config/fs02/upgrade-note.txt", "CHG-1182: smbauditd on FS02 upgraded from 1.4.2 to 2.0.0 on 2026-02-18 06:30 UTC. "
      "FS01 stays on 1.4.2 until March.\n")

# copies of the IT scripts share taken by the IR team
SCRIPT_TEXT = {
    "map_drives.ps1": "# Map department drives at logon\n$map = @{ 'P:' = '\\\\fs02\\projects'; 'H:' = \"\\\\fs01\\home\\$env:USERNAME\" }\n"
                      "foreach ($k in $map.Keys) { New-PSDrive -Name $k.TrimEnd(':') -PSProvider FileSystem -Root $map[$k] -Persist }\n",
    "printer_deploy.ps1": "# Deploy floor printers\nAdd-Printer -ConnectionName '\\\\prn01\\PRN-3A'\nAdd-Printer -ConnectionName '\\\\prn01\\PRN-4A'\n",
    "nas_sync.ps1": "# Nightly sync of project folders to NAS01. Runs on NAS01 as svc_nassync.\n"
                    "$cred = Import-Clixml -Path \"$PSScriptRoot\\nas_sync.cred\"   # DPAPI, only readable by svc_nassync on NAS01\n"
                    "robocopy \\\\fs02\\projects \\\\nas01\\mirror\\projects /MIR /XO /R:1 /W:1 /LOG:C:\\logs\\nas_sync.log\n",
    "nas_sync.cred": None,
    "backup_rotate.ps1": "# Rotate backup sets on BKP01\n$cred = Get-Credential -UserName 'NVH\\svc_backup' -Message 'Backup account'\n"
                         "Invoke-Command -ComputerName bkp01 -Credential $cred -ScriptBlock { Remove-Item D:\\sets\\old\\* -Recurse }\n",
    "old\\nas_sync_v1.ps1": "# OLD VERSION - replaced by nas_sync.ps1 in 2023, kept for reference\n"
                            "$User = 'NVH\\svc_nassync'\n"
                            "$Pass = ConvertTo-SecureString '[REDACTED BY IR: plaintext password, still valid on 2026-02-20]' -AsPlainText -Force\n"
                            "$cred = New-Object System.Management.Automation.PSCredential($User, $Pass)\n"
                            "New-PSDrive -Name S -PSProvider FileSystem -Root \\\\fs02\\projects -Credential $cred\n"
                            "robocopy S:\\ \\\\nas01\\mirror\\projects /MIR\n",
    "old\\backup_rotate_2019.ps1": "# 2019 version\n$User = 'NVH\\svc_backup'\n"
                                   "$Pass = ConvertTo-SecureString '[REDACTED BY IR: plaintext password, changed in 2021, not valid in 2026]' -AsPlainText -Force\n"
                                   "$cred = New-Object System.Management.Automation.PSCredential($User, $Pass)\n",
    "old\\inventory.vbs": "' Inventory script\nSet objWMI = GetObject(\"winmgmts:\\\\.\\root\\cimv2\")\n",
    "old\\map_drives_2018.bat": "net use P: \\\\fs02\\projects /persistent:yes\n",
}
for s_ in IT_SCRIPTS:
    txt = SCRIPT_TEXT.get(s_, f"# {s_}\n# maintenance script, no credentials\nWrite-Output 'done'\n")
    if txt is None:
        write_bytes(f"fileshare_copy/fs01/it$/scripts/{s_.replace(chr(92), '/')}", TR_COPY.randbytes(1184))
        continue
    write(f"fileshare_copy/fs01/it$/scripts/{s_.replace(chr(92), '/')}", txt)
write("fileshare_copy/NOTE.txt", "Copy of \\\\fs01\\it$\\scripts taken by the IR team on 2026-03-02. Passwords found in "
      "clear text were replaced by a note in square brackets after they were checked against the directory.\n")

# intel
buf = io.StringIO()
cw = csv.writer(buf)
cw.writerow(["network", "prefix_len", "asn", "organisation", "country", "type"])
for row in RESIDENTIAL + HOSTING:
    cw.writerow(row)
for i in range(30):  # filler rows; their network numbers are private-use ASNs (RFC 6996)
    cw.writerow([f"{R.randint(60, 220)}.{R.randint(0, 255)}.0.0", 16, f"AS{4200000000 + R.randint(1000, 60000)}",
                 R.choice(["Tundra Carrier", "GlobalNet", "Baltic Broadband", "Iberia Fibra", "Pacific Hosting"]),
                 R.choice(["SE", "DK", "FI", "DE", "ES", "US"]), R.choice(["residential", "business", "hosting"])])
write("intel/ip_ranges.csv", buf.getvalue())
write("intel/threat_feed_2026-02.json", json.dumps({"provider": "Threatfeed (excerpt)", "indicators": [
    {"type": "domain", "value": "secure-docs-nordvik.example", "first_seen": "2026-02-09", "tags": ["phishing"]},
    {"type": "ip", "value": "198.51.100.205", "first_seen": "2026-02-09", "tags": ["phishing-infra"]},
    {"type": "domain", "value": "bad-updates.example", "first_seen": "2026-01-14", "tags": ["malware"]},
    {"type": "ip", "value": "192.0.2.140", "first_seen": "2026-02-02", "tags": ["scanner"]},
    {"type": "domain", "value": "img-cache-relay.example", "first_seen": "2026-02-20", "tags": ["malware-c2"]},
]}, indent=2))

# ----------------------------------------------------------------------------------------------
# Write the log sources
# ----------------------------------------------------------------------------------------------
def dayk(t):
    return t.strftime("%Y%m%d")


# proxy
for px, rows in proxy.items():
    by = {}
    for t, line in sorted(rows, key=lambda x: x[0]):
        by.setdefault(dayk(t), []).append(line)
    for k in sorted(by):
        write(f"proxy/{px}/access-{k}.log", "\n".join(by[k]) + "\n")

# vpn: syslog, local time (Europe/Oslo), rotated at local midnight
by = {}
for t, pid, msg in sorted(vpn, key=lambda x: x[0]):
    lt = t + OSLO
    by.setdefault(dayk(lt), []).append(f"{syslog_ts(lt)} vpngw01 vpnd[{pid}]: {msg}")
for k in sorted(by):
    write(f"vpn/vpnd.log-{k}", "\n".join(by[k]) + "\n")

# dhcp
by = {}
for t, line in sorted(dhcp, key=lambda x: x[0]):
    by.setdefault(dayk(t), []).append(line)
for k in sorted(by):
    write(f"dhcp/dhcpd-{k}.log", "\n".join(by[k]) + "\n")

# SIEM: format changes on 17 Feb
SIEM_SWITCH = datetime(2026, 2, 17)
by = {}
for e in sorted(winsec, key=lambda x: x["t"]):
    by.setdefault(dayk(e["t"]), []).append(e)
for k in sorted(by):
    buf = io.StringIO()
    cw = csv.writer(buf)
    new = datetime.strptime(k, "%Y%m%d") >= SIEM_SWITCH
    if not new:
        cw.writerow(["TimeCreated", "Computer", "EventID", "TargetUserName", "TargetDomainName", "LogonType",
                     "IpAddress", "IpPort", "LogonProcessName", "AuthenticationPackageName", "Status"])
    else:
        cw.writerow(["@timestamp", "host.name", "event.code", "user.name", "user.domain", "winlog.logon.type",
                     "source.ip", "source.port", "winlog.logon.process", "winlog.auth_package", "event.outcome"])
    for e in by[k]:
        lp = {10: "User32", 3: "NtLmSsp", 5: "Advapi"}.get(e["ltype"], "Kerberos")
        ap = "Negotiate" if e["ltype"] == 10 else ("NTLM" if e["ltype"] == 3 else "Negotiate")
        comp = f"{e['computer']}.nvh.local"
        if not new:
            cw.writerow([iso_z(e["t"]), comp, e["eid"], e["user"], ADDOM if e["user"] != "SYSTEM" else "NT AUTHORITY",
                         e["ltype"], e["ip"], e["port"], lp, ap, e["status"]])
        else:
            cw.writerow([int(epoch(e["t"]) * 1000), comp.lower(), e["eid"], e["user"],
                         ADDOM if e["user"] != "SYSTEM" else "NT AUTHORITY", e["ltype"], e["ip"], e["port"], lp, ap,
                         "success" if e["eid"] == 4624 else "failure"])
    write(f"siem/winsec-{k}.csv", buf.getvalue())

# file audit, binary
FS02_V2 = T("2026-02-18 00:00:00")


def ip_u32(ip):
    a = [int(x) for x in ip.split(".")]
    return struct.pack(">BBBB", *a)


for srv, rows in fal.items():
    by = {}
    for r in sorted(rows, key=lambda x: x["t"]):
        by.setdefault(dayk(r["t"]), []).append(r)
    for k in sorted(by):
        day = datetime.strptime(k, "%Y%m%d")
        version = 2 if (srv == "fs02" and day >= FS02_V2) else 1
        recs = []
        for r in by[k]:
            ms = int((r["t"] - day).total_seconds() * 1000)
            sid = SID[r["user"]]
            pth = r["path"].encode("utf-8")
            body = struct.pack("<IBB", ms, r["op"], r["status"]) + ip_u32(r["ip"])
            if version == 2:
                body += struct.pack("<I", r["session"])
            body += struct.pack("<B", len(sid)) + sid + struct.pack("<H", len(pth)) + pth + struct.pack("<Q", r["bytes"])
            recs.append(struct.pack("<H", len(body) + 2) + body)
        hdr = b"FAL1" + struct.pack("<HH", version, 0) + srv.upper().encode().ljust(16, b"\0") + \
            struct.pack("<II", int(epoch(day)), len(recs))
        write_bytes(f"fileaudit/{srv}/{srv}-{k}.fal", hdr + b"".join(recs))
write("fileaudit/FORMAT.txt", """smbauditd binary audit log (.fal), one file per server per UTC day
====================================================================

All integers are little-endian unless stated otherwise.

File header, 32 bytes
  0   4   magic          ASCII "FAL1"
  4   2   version        1
  6   2   reserved       0
  8  16   server         ASCII, NUL padded
 24   4   base_time      unix seconds, 00:00:00 UTC of the day the file covers
 28   4   record_count

Records follow the header back to back.
  0   2   rec_len        length of the whole record in bytes, including this field
  2   4   t_ms           milliseconds since base_time
  6   1   op             1 open for read, 2 write, 3 create, 4 delete, 5 rename, 6 list directory
  7   1   status         0 success, 1 access denied
  8   4   client         IPv4 address of the SMB client, network byte order (big-endian)
 12   1   sid_len        length of the account SID in bytes
 13   n   sid            binary SID of the account (the same encoding as objectSid in the directory)
  .   2   path_len
  .   m   path           UTF-8, full UNC path
  .   8   bytes          bytes read or written by the operation (0 for other operations)
""")

# DNS: ns1 BIND query log (with rpz lines), ns2 JSON lines
by1, by2 = {}, {}
dns.sort(key=lambda x: x["t"])
for q in dns:
    t = q["t"]
    if q["res"] == "ns1":
        ts_ = t.strftime("%d-%b-%Y %H:%M:%S.") + f"{t.microsecond // 1000:03d}"
        ptr = f"0x7f3a{R.randint(0x10000000, 0xffffffff):08x}"
        lines = [f"{ts_} queries: info: client @{ptr} {q['client']}#{q['port']} ({q['qname']}): query: {q['qname']} "
                 f"IN {q['qtype']} +E(0)K ({SERVERS['NS1']})"]
        if q["rpz"]:
            t2 = t + timedelta(microseconds=R.randint(150, 900))
            ts2 = t2.strftime("%d-%b-%Y %H:%M:%S.") + f"{t2.microsecond // 1000:03d}"
            zone = "rpz.nvh.local" if q["qname"].endswith(D1) else "feed.rpz.threatfeed.example"
            lines.append(f"{ts2} rpz: info: client @{ptr} {q['client']}#{q['port']} ({q['qname']}): rpz QNAME NXDOMAIN "
                         f"rewrite {q['qname']}/{q['qtype']}/IN via {q['qname']}.{zone}")
        by1.setdefault(dayk(t), []).extend(lines)
    else:
        tun = q["qname"].endswith(D1) or q["qname"].endswith(D2)
        rc = "NXDOMAIN" if q["rpz"] else ("NXDOMAIN" if (not tun and R.random() < 0.01) else "NOERROR")
        zone = None
        if q["rpz"]:
            zone = "rpz.nvh.local" if q["qname"].endswith(D1) else "feed.rpz.threatfeed.example"
        rec = {"time": t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond:06d}Z", "client": q["client"],
               "port": q["port"], "qname": q["qname"] + ".", "qtype": q["qtype"], "rcode": rc, "rpz_zone": zone}
        by2.setdefault(dayk(t), []).append(json.dumps(rec, separators=(",", ":")))
for k in sorted(by1):
    write(f"dns/ns1/query.log.{k}", "\n".join(by1[k]) + "\n")
for k in sorted(by2):
    d = datetime.strptime(k, "%Y%m%d")
    write(f"dns/ns2/dnslog-{d:%Y-%m-%d}.jsonl", "\n".join(by2[k]) + "\n")

# mail and gateway
by = {}
for t, text in sorted(mails, key=lambda x: x[0]):
    by.setdefault(t.strftime("%Y-%m-%d"), []).append(text)
for k in sorted(by):
    for i, text in enumerate(by[k]):
        write(f"mail/{k}/{i + 1:03d}.eml", text)
by = {}
for r in sorted(mailgw, key=lambda x: (x["t"], x["rcpt"])):
    by.setdefault(dayk(r["t"]), []).append(r)
for k in sorted(by):
    buf = io.StringIO()
    cw = csv.writer(buf)
    cw.writerow(["time_utc", "message_id", "env_from", "rcpt_to", "subject", "size", "client_ip", "spam_score", "verdict"])
    for r in by[k]:
        cw.writerow([r["t"].strftime("%Y-%m-%d %H:%M:%S"), r["mid"], r["from"], r["rcpt"], r["subject"], r["size"],
                     r["src_ip"], r["score"], r["verdict"]])
    write(f"mailgw/mailgw-{k}.csv", buf.getvalue())

write("README.txt", """Nordvik Hydrographics AS - evidence collected for the February 2026 intrusion
==========================================================================

Collected 2-3 March 2026 by the external IR team. Each folder is a copy of what the named system holds for
2 February - 1 March 2026; nothing has been filtered or normalised.

  mail/        delivered mail, journal copy, one file per message, by delivery date
  mailgw/      mail gateway decisions, one row per recipient
  proxy/       web proxies: proxy-01 (desktops, authenticated) and proxy-02 (laptops and Wi-Fi, transparent)
  vpn/         remote access gateway vpngw01 (syslog)
  siem/        Windows logon events forwarded by the servers (the SIEM was migrated during the period)
  fileaudit/   SMB audit logs of the file servers FS01 and FS02 (binary; see FORMAT.txt)
  dns/         query logs of the internal resolvers ns1 and ns2
  dhcp/        DHCP server log
  directory/   Active Directory export and change audit
  hr/          staff list
  assets/      asset register
  helpdesk/    service desk tickets
  chat/        chat exports
  config/      configuration files and notes from the systems above
  fileshare_copy/  copy of the IT scripts share on FS01
  intel/       IP range ownership and a threat feed excerpt

Workstations do not forward their own event logs to the SIEM.
""")

answer = {
    "q1": GROUND_PHISH_MID,
    "q2": INGRID_NEW,
    "q3": S1_START.strftime("%Y-%m-%d %H:%M:%S"),
    "q4": sorted([X1, X2, X3]),
    "q5": "TS02",
    "q6": "svc_nassync",
    "q7": PW_FILE.replace("\\", "/"),
    "q8": len(attacker_reads_fs02),
    "q9": ARCHIVE.replace("\\", "/"),
    "q10": "WS-GIS-07",
    "q11": sorted([D1, D2]),
    "q12": DELIVERED_BYTES,
}
fs02_ok = [r for r in fal["fs02"] if r["op"] == 1 and r["status"] == 0]
seen_seq = {q[2] for q in TQ}
side = {
    "chunks_total": len(chunks), "delivered_chunks": len(delivered), "tunnel_queries": len(TQ),
    "tunnel_end": str(TUNNEL_END), "archive_size": ARCHIVE_SIZE,
    "trap_q1_mats_mid": ph["modegard"]["mid"],
    "trap_q3_local": (S1_START + OSLO).strftime("%Y-%m-%d %H:%M:%S"),
    "trap_q8_svc_from_ts02_only": len({r["path"] for r in fs02_ok if r["user"] == "svc_nassync" and r["ip"] == TS02_IP}),
    "trap_q8_all_svc_nassync": len({r["path"] for r in fs02_ok if r["user"] == "svc_nassync"}),
    "trap_q8_with_denied": len(attacker_reads_fs02 | set(P2310C[:4])),
    "trap_q8_v1_files_only": len({r["path"] for r in fs02_ok if r["t"] < FS02_V2 and r["ip"] == TS02_IP and
                                  (r["user"] == "svc_nassync")}),
    "trap_q12_no_dedupe": sum(len(chunks[q[2]]) for q in TQ if not q[4]),
    "trap_q12_incl_blocked_seq": sum(len(chunks[x]) for x in seen_seq),
    "trap_q12_domain1_only": sum(len(chunks[x]) for x in {q[2] for q in TQ if not q[4] and q[3] == D1}),
    "trap_q12_ns1_only": sum(len(chunks[x]) for x in {q[2] for q in TQ if not q[4] and q[1] == "ns1"}),
}
print(json.dumps(side))
print(json.dumps(answer, ensure_ascii=False))
