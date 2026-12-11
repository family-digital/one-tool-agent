#!/usr/bin/env python3
"""Reference solution for li-tunnel-exfil: reads data/ and prints the answer object as one JSON line."""
import base64
import csv
import glob
import ipaddress
import json
import os
import re
import struct
from datetime import datetime, timedelta

import openpyxl

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def P(*a):
    return os.path.join(D, *a)


# ---------------------------------------------------------------- directory: renames and SIDs
renames = {}  # old -> (time, new)
with open(P("directory", "ad_change_audit.csv"), newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["event_id"] == "4781":
            renames[r["old_value"]] = (datetime.strptime(r["time_utc"], "%Y-%m-%d %H:%M:%S"), r["new_value"])


def final_name(u):
    while u in renames:
        u = renames[u][1]
    return u


def aliases(u):
    out = {u}
    changed = True
    while changed:
        changed = False
        for old, (_, new) in renames.items():
            if (new in out) != (old in out):
                out |= {old, new}
                changed = True
    return out


sid2user = {}
cur = {}
with open(P("directory", "ad_users_20260301.ldif"), encoding="utf-8") as f:
    for line in f.read().split("\n"):
        if not line.strip():
            if "sAMAccountName" in cur and "objectSid" in cur:
                sid2user[cur["objectSid"]] = cur["sAMAccountName"]
            cur = {}
            continue
        if line.startswith("sAMAccountName: "):
            cur["sAMAccountName"] = line.split(": ", 1)[1]
        elif line.startswith("objectSid:: "):
            cur["objectSid"] = base64.b64decode(line.split(":: ", 1)[1])

# ---------------------------------------------------------------- assets and IP ranges
wb = openpyxl.load_workbook(P("assets", "asset_register.xlsx"), read_only=True)
assets = [r for r in wb.active.iter_rows(min_row=2, values_only=True)]
server_ip = {}
for r in assets:
    if r[1] == "Server" and r[6] and r[6].startswith("IP "):
        server_ip[r[6][3:]] = r[0]
ranges = []
with open(P("intel", "ip_ranges.csv"), newline="") as f:
    for r in csv.DictReader(f):
        ranges.append((ipaddress.ip_network(f"{r['network']}/{r['prefix_len']}", strict=False), r["type"], r["organisation"]))


def ip_type(ip):
    a = ipaddress.ip_address(ip)
    for net, typ, org in ranges:
        if a in net:
            return typ, org
    return None, None


# ---------------------------------------------------------------- VPN (syslog in Europe/Oslo = UTC+1 in February)
assert open(P("config", "vpngw01", "timezone")).read().strip() == "Europe/Oslo"
vpn = []
for fn in sorted(glob.glob(P("vpn", "vpnd.log-*"))):
    year = int(os.path.basename(fn)[-8:-4])
    for line in open(fn, encoding="utf-8"):
        m = re.match(r"(\w{3}) +(\d+) (\d\d:\d\d:\d\d) vpngw01 vpnd\[\d+\]: (\S+) (.*)", line)
        lt = datetime.strptime(f"{year} {m.group(1)} {m.group(2)} {m.group(3)}", "%Y %b %d %H:%M:%S")
        kv = dict(x.split("=", 1) for x in m.group(5).split())
        vpn.append({"t": lt - timedelta(hours=1), "ev": m.group(4), **kv})

# ---------------------------------------------------------------- mail and proxy: who submitted credentials
mails = []
for fn in sorted(glob.glob(P("mail", "*", "*.eml"))):
    txt = open(fn, encoding="utf-8").read()
    head, body = txt.split("\n\n", 1)
    h = {}
    for line in head.split("\n"):
        k, v = line.split(": ", 1)
        h[k] = v
    mails.append((h, body))
proxy_posts = []
for fn in sorted(glob.glob(P("proxy", "*", "*.log"))):
    for line in open(fn, encoding="utf-8"):
        parts = line.split()
        if parts[5] == "POST":
            proxy_posts.append((float(parts[0]), parts[2], parts[6], parts[7]))
lure = {}  # token -> (recipient account, message-id)
for h, body in mails:
    if "X-PhishGuard-Campaign" in h:
        continue  # the awareness simulation
    for url in re.findall(r"https://\S+", body):
        m = re.search(r"[?&]t=([0-9a-f]+)", url)
        host = url.split("/")[2]
        if m and not host.endswith("nordvik.example"):
            rcpt = re.search(r"<([^@>]+)@", h["To"]).group(1)
            lure[m.group(1)] = (rcpt, h["Message-ID"], host)
submitted = {}
for ts, ip, url, user in proxy_posts:
    m = re.search(r"[?&]t=([0-9a-f]+)", url)
    if m and m.group(1) in lure:
        rcpt, mid, host = lure[m.group(1)]
        submitted[rcpt] = mid

# which of them was then used from outside, successfully
victim = None
for e in sorted(vpn, key=lambda x: x["t"]):
    if e["ev"] == "SESSION-START" and ip_type(e["src"].split(":")[0])[0] == "hosting":
        for u in submitted:
            if e["user"] in aliases(u):
                victim = victim or u
q1 = submitted[victim]
q2 = final_name(victim)
victim_names = aliases(victim)
others = set().union(*[aliases(u) for u in submitted])

# attacker sessions: victim's sessions from hosting space
sessions = {}
for e in vpn:
    if e["ev"] == "SESSION-START" and e["user"] in victim_names and ip_type(e["src"].split(":")[0])[0] == "hosting":
        sessions[e["sid"]] = {"start": e["t"], "vip": e["vip"], "src": e["src"].split(":")[0]}
for e in vpn:
    if e["ev"] == "SESSION-END" and e["sid"] in sessions:
        sessions[e["sid"]]["end"] = e["t"]
att = sorted(sessions.values(), key=lambda x: x["start"])
q3 = att[0]["start"].strftime("%Y-%m-%d %H:%M:%S")
att_ips = {s["src"] for s in att}
for e in vpn:
    if e["ev"] == "AUTH" and e["user"] in others and ip_type(e["src"].split(":")[0])[0] == "hosting":
        att_ips.add(e["src"].split(":")[0])
q4 = sorted(att_ips)

# ---------------------------------------------------------------- SIEM (two export formats)
win = []
for fn in sorted(glob.glob(P("siem", "winsec-*.csv"))):
    with open(fn, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if "TimeCreated" in r:
                t = datetime.strptime(r["TimeCreated"], "%Y-%m-%dT%H:%M:%S.%fZ")
                win.append({"t": t, "host": r["Computer"].split(".")[0].upper(), "eid": r["EventID"],
                            "user": r["TargetUserName"], "lt": r["LogonType"], "ip": r["IpAddress"]})
            else:
                t = datetime(1970, 1, 1) + timedelta(milliseconds=int(r["@timestamp"]))
                win.append({"t": t, "host": r["host.name"].split(".")[0].upper(), "eid": r["event.code"],
                            "user": r["user.name"], "lt": r["winlog.logon.type"], "ip": r["source.ip"]})
win.sort(key=lambda x: x["t"])


def in_att(t, slack=timedelta(0)):
    return any(s["start"] - slack <= t <= s["end"] + slack for s in att)


s0 = att[0]
first = [w for w in win if w["ip"] == s0["vip"] and s0["start"] <= w["t"] <= s0["end"] and w["eid"] == "4624"]
q5 = first[0]["host"]
ts_ip = [ip for ip, n in server_ip.items() if n == q5][0]
esc = [w for w in win if w["ip"] == ts_ip and w["eid"] == "4624" and in_att(w["t"]) and w["user"] not in victim_names]
q6 = esc[0]["user"]


# ---------------------------------------------------------------- file audit (.fal v1 and v2)
def read_fal(fn):
    b = open(fn, "rb").read()
    assert b[:4] == b"FAL1"
    ver = struct.unpack_from("<H", b, 4)[0]
    base = datetime(1970, 1, 1) + timedelta(seconds=struct.unpack_from("<I", b, 24)[0])
    n = struct.unpack_from("<I", b, 28)[0]
    off = 32
    out = []
    for _ in range(n):
        ln = struct.unpack_from("<H", b, off)[0]
        rec = b[off:off + ln]
        p = 2
        ms, op, st = struct.unpack_from("<IBB", rec, p)
        p += 6
        ip = ".".join(str(x) for x in rec[p:p + 4])
        p += 4
        if ver == 2:
            p += 4
        sl = rec[p]
        sid = rec[p + 1:p + 1 + sl]
        p += 1 + sl
        pl = struct.unpack_from("<H", rec, p)[0]
        path = rec[p + 2:p + 2 + pl].decode("utf-8")
        p += 2 + pl
        nbytes = struct.unpack_from("<Q", rec, p)[0]
        out.append({"t": base + timedelta(milliseconds=ms), "op": op, "st": st, "ip": ip,
                    "user": sid2user[bytes(sid)], "path": path, "bytes": nbytes})
        off += ln
    return out


fal = {s: [r for fn in sorted(glob.glob(P("fileaudit", s, "*.fal"))) for r in read_fal(fn)] for s in ("fs01", "fs02")}
# q7: scripts that hold a valid clear-text password for the escalation account, read by the attacker
script_dir = P("fileshare_copy", "fs01", "it$", "scripts")
holders = []
for root, _, files in os.walk(script_dir):
    for fn in files:
        try:
            txt = open(os.path.join(root, fn), encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        if q6 in txt and "plaintext password, still valid" in txt:
            rel = os.path.relpath(os.path.join(root, fn), script_dir).replace(os.sep, "\\")
            holders.append("\\\\fs01\\it$\\scripts\\" + rel)
read_by_att = {r["path"] for r in fal["fs01"] if r["op"] == 1 and r["st"] == 0 and r["user"] in victim_names
               and r["ip"] == ts_ip and in_att(r["t"])}
q7 = [h for h in holders if h in read_by_att][0]
# q8: successful reads on fs02 by the attacker: the escalation account from the terminal server, and the victim's
# account from the terminal server during attacker VPN sessions
q8 = len({r["path"] for r in fal["fs02"] if r["op"] == 1 and r["st"] == 0 and r["ip"] == ts_ip and
          (r["user"] == q6 or (r["user"] in victim_names and in_att(r["t"])))})
# q9: what the escalation account wrote on fs01
writes = sorted({r["path"] for r in fal["fs01"] if r["user"] == q6 and r["op"] in (2, 3)})
assert len(writes) == 1, writes
q9 = writes[0]

# ---------------------------------------------------------------- DNS
dnsq = []  # (t, resolver, client, qname, blocked)
for fn in sorted(glob.glob(P("dns", "ns1", "query.log.*"))):
    rpz = set()
    lines = open(fn, encoding="utf-8").read().splitlines()
    for line in lines:
        if " rpz: " in line:
            m = re.search(r"client @\S+ (\S+)#(\d+) \((\S+)\)", line)
            rpz.add((m.group(1), m.group(2), m.group(3)))
    for line in lines:
        if " queries: " in line:
            m = re.match(r"(\S+ \S+) queries: info: client @\S+ (\S+)#(\d+) \((\S+)\): query: \S+ IN (\S+)", line)
            t = datetime.strptime(m.group(1), "%d-%b-%Y %H:%M:%S.%f")
            dnsq.append((t, "ns1", m.group(2), m.group(4).lower(), (m.group(2), m.group(3), m.group(4)) in rpz))
for fn in sorted(glob.glob(P("dns", "ns2", "*.jsonl"))):
    for line in open(fn, encoding="utf-8"):
        r = json.loads(line)
        t = datetime.strptime(r["time"], "%Y-%m-%dT%H:%M:%S.%fZ")
        dnsq.append((t, "ns2", r["client"], r["qname"].rstrip(".").lower(), r["rpz_zone"] is not None))
B32 = re.compile(r"^[a-z2-7]{28,63}$")
tun = [q for q in dnsq if len(q[3].split(".")) == 5 and B32.match(q[3].split(".")[0])]
clients = {}
for q in tun:
    clients[q[2]] = clients.get(q[2], 0) + 1
src = max(clients, key=clients.get)
tun = [q for q in tun if q[2] == src]
q11 = sorted({".".join(q[3].split(".")[-2:]) for q in tun})
delivered = {}
for t, res, cl, qname, blocked in tun:
    if blocked:
        continue
    lab, seq, sid = qname.split(".")[:3]
    data = base64.b32decode(lab.upper() + "=" * (-len(lab) % 8))
    delivered[(sid, int(seq, 16))] = len(data)
q12 = sum(delivered.values())

# q10: DHCP lease for the source address during the tunnel
t_first, t_last = min(q[0] for q in tun), max(q[0] for q in tun)
acks = []
for fn in sorted(glob.glob(P("dhcp", "dhcpd-*.log"))):
    year = int(os.path.basename(fn)[6:10])
    for line in open(fn, encoding="utf-8"):
        m = re.match(r"(\w{3}) +(\d+) (\S+) dhcp01 dhcpd\[\d+\]: DHCPACK on (\S+) to \S+ \((\S+)\)", line)
        if m and m.group(4) == src:
            acks.append((datetime.strptime(f"{year} {m.group(1)} {m.group(2)} {m.group(3)}", "%Y %b %d %H:%M:%S"),
                         m.group(5)))
acks.sort()
holders = {h for t, h in acks if t_first - timedelta(hours=8) <= t <= t_last}
assert len(holders) == 1, holders
q10 = holders.pop()

q7 = q7.replace("\\", "/")
q9 = q9.replace("\\", "/")
print(json.dumps({"q1": q1, "q2": q2, "q3": q3, "q4": q4, "q5": q5, "q6": q6, "q7": q7, "q8": q8, "q9": q9,
                  "q10": q10, "q11": q11, "q12": q12}, ensure_ascii=False))
