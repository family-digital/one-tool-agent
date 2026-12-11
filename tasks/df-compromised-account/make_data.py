"""Generate data/ for df-compromised-account and print the ground-truth answer."""
import csv
import ipaddress
import json
import os
import random
import shutil
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
R = random.Random(271828)
UTC = timezone.utc
LA = ZoneInfo("America/Los_Angeles")
WEB_TZ = timezone(timedelta(hours=1))
DOMAIN = "brightwell-labs.example"

D0 = datetime(2026, 11, 2, tzinfo=UTC)
NDAYS = 14

UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:144.0) Gecko/20100101 Firefox/144.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
]
FIRST = ["anna", "ben", "carla", "david", "elena", "farid", "grace", "hugo", "ines", "jonas", "karin", "liam", "maria",
         "nils", "olga", "pavel", "quinn", "rosa", "sven", "tara", "umar", "vera", "wim", "xenia", "yusuf", "zoe",
         "aiko", "bruno", "chloe", "dmitri", "emma", "felix", "greta", "hanna", "ivan", "julia", "kofi", "lena"]
LAST = ["lopez", "berg", "novak", "smith", "okafor", "jensen", "rossi", "meyer", "kowalski", "tanaka", "silva", "ivanova",
        "dubois", "larsen", "moreau", "fischer", "haddad", "nguyen", "costa", "weber", "lindqvist", "brandt", "mendes"]


# Every address is in the documentation ranges (RFC 5737), so none names a real machine. The VPN has two blocks
# of its own; every other address is drawn as four numbers, as a random public address would be, and given the
# next address of a fixed shuffle of the rest of those ranges; the same draws give the same address.
VPN = [ipaddress.ip_network("203.0.113.64/27"), ipaddress.ip_network("203.0.113.128/26")]
POOL = [str(a) for net in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
        for a in ipaddress.ip_network(net).hosts() if not any(a in v for v in VPN)]
random.Random(5737).shuffle(POOL)
GIVEN = {}  # four draws -> address


def rand_ip():
    while True:
        a = R.randint(23, 223)
        if a in (100, 127, 169, 172, 192, 198, 203, 10):
            continue
        drawn = (a, R.randint(0, 255), R.randint(0, 255), R.randint(1, 254))
        if drawn not in GIVEN:
            if len(GIVEN) == len(POOL):
                raise SystemExit(f"rand_ip: more than {len(POOL)} addresses drawn, and the documentation ranges "
                                 "outside the VPN's blocks hold no more")
            GIVEN[drawn] = POOL[len(GIVEN)]
        return GIVEN[drawn]


def vpn_ip():
    net = R.choice(VPN)
    return str(net[R.randint(1, net.num_addresses - 2)])


def did():
    return f"d_{R.getrandbits(40):010x}"


def sid():
    return f"{R.getrandbits(64):016x}"


auth = []   # (ts, dict)
mfa = []    # (ts, email, result)
web = []    # (ts, line-parts dict)


def push(ts, emp, result):
    mfa.append((ts, emp["email"], result))


def login(emp, t, ip, device, ua, typed=None, pushes=("Approved",), typo=False):
    """Simulate a login; returns (session id, time) or (None, time)."""
    typed = typed or (emp["user"] if R.random() < 0.6 else emp["email"])
    if typo:
        auth.append((t, {"event": "password_check", "login": typed, "ip": ip, "device": device, "ua": ua,
                         "result": "bad_password"}))
        t += R.uniform(4, 20)
    auth.append((t, {"event": "password_check", "login": typed, "ip": ip, "device": device, "ua": ua, "result": "ok"}))
    if emp["mfa"] == "push":
        for res in pushes:
            t += R.uniform(3, 15) if res != "Timeout" else 60
            push(t, emp, res)
            if res == "Approved":
                break
        else:
            return None, t
        t += R.uniform(0.5, 2)
    s = sid()
    auth.append((t + 0.2, {"event": "session_issued", "user": emp["user"], "ip": ip, "device": device, "session": s}))
    return s, t + 0.2


def browse(emp, s, t, t_end, ip_fn, ua, export_rate=0.08, exports=None):
    """Web activity in a session between t and t_end."""
    while t < t_end:
        r = R.random()
        if exports is not None:
            path, status, rec = exports.pop(0) if exports else (None, None, None)
            if path is None:
                break
        elif r < export_rate:
            ds = R.choice(["invoices", "tickets", "orders", "customers", "usage"])
            n = R.randint(20, 1800)
            path, status, rec = f"/api/v2/reports/export?dataset={ds}&page=1", 200, n
        elif r < 0.45:
            path, status, rec = R.choice(["/app/dashboard", "/app/inbox", "/app/reports", "/app/settings"]), 200, None
        elif r < 0.75:
            path, status, rec = f"/api/v2/search?q={R.choice(['acme', 'renewal', 'refund', 'q3', 'contract', 'sla'])}", 200, None
        else:
            path, status, rec = f"/api/v2/customers/{R.randint(10000, 99999)}", R.choice([200, 200, 200, 404]), None
        web.append((t, {"ip": ip_fn(), "user": emp["user"], "path": path, "status": status, "rec": rec,
                        "ua": ua, "sid": s}))
        t += R.expovariate(1 / 700) if exports is None else R.uniform(20, 140)
    return t


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    for sub in ("auth", "mfa", "web", "directory", "network"):
        os.makedirs(os.path.join(OUT, sub))

    emps = []
    used = set()
    office_ips = [rand_ip(), rand_ip()]
    while len(emps) < 150:
        f, l = R.choice(FIRST), R.choice(LAST)
        user = f"{f[0]}{l}"
        if user in used:
            user = f"{f[:2]}{l}"
        if user in used:
            continue
        used.add(user)
        emps.append({"user": user, "email": f"{f}.{l}@{DOMAIN}", "name": f"{f.title()} {l.title()}",
                     "dept": R.choice(["Sales", "Support", "Finance", "Engineering", "Marketing", "Operations", "Legal"]),
                     "mfa": "push" if R.random() < 0.85 else "none",
                     "devices": [did() for _ in range(R.choice([1, 1, 2]))],
                     "home": rand_ip(), "office": R.choice(office_ips), "ua": R.choice(UAS)})
    by_user = {e["user"]: e for e in emps}

    # roles
    mfa_users = [e for e in emps if e["mfa"] == "push"]
    nomfa = [e for e in emps if e["mfa"] == "none"]
    real, dA, dD4, dD3, dD5 = R.sample(mfa_users, 5)
    dB = R.choice(nomfa)
    real["devices"] = real["devices"][:1]  # every device the victim owns is seen before the attack

    # ---- normal activity ----
    special_new_dev = {}
    for day in range(NDAYS):
        d = D0 + timedelta(days=day)
        weekend = d.weekday() >= 5
        for e in emps:
            if weekend and R.random() > 0.08:
                continue
            if not weekend and R.random() < 0.08:
                continue
            for k in range(1 if R.random() < 0.8 else 2):
                start = d + timedelta(hours=R.uniform(6.5, 9.5) if k == 0 else R.uniform(17, 20))
                r = R.random()
                ip = e["office"] if r < 0.45 else e["home"] if r < 0.8 else vpn_ip()
                dev = R.choice(e["devices"])
                pushes = ("Approved",) if R.random() < 0.95 else ("Timeout", "Approved")
                s, t = login(e, start.timestamp(), ip, dev, e["ua"], pushes=pushes, typo=R.random() < 0.07)
                if s:
                    end = t + R.uniform(1.5, 9) * 3600
                    browse(e, s, t + 5, end, (lambda ip=ip: ip), e["ua"])

    # ---- credential stuffing: 6 Nov 01:10-03:40 UTC ----
    s0 = datetime(2026, 11, 6, 1, 10, tzinfo=UTC).timestamp()
    bot_ips = [rand_ip() for _ in range(55)]
    outside = ["mailbox.example", "webpost.example", "inbox.example", "postfach.example", "pochta.example",
               "letterbox.example"]
    targets = R.sample([e for e in emps if e not in (real, dA, dD4, dB, dD3, dD5)], 40) + [dD3, dD5]
    attempts = []
    for _ in range(2600):
        r = R.random()
        if r < 0.55:
            login_s = f"{R.choice(FIRST)}.{R.choice(LAST)}{R.randint(1, 99)}@{R.choice(outside)}"
            res = "unknown_user"
        elif r < 0.85:
            login_s = f"{R.choice(FIRST)}{R.randint(1, 999)}.{R.choice(LAST)}@{DOMAIN}"
            res = "unknown_user"
        else:
            e = R.choice(targets)
            login_s = e["email"] if R.random() < 0.7 else e["email"].title()
            res = "bad_password"
        attempts.append((login_s, res, None))
    # the real victim's address was typed with capitals in the combo list, e.g. Maria.Lopez@...
    hits = [(dA["email"], dA), (dB["email"], dB), (dD4["email"], dD4),
            (real["email"].split("@")[0].title() + "@" + DOMAIN, real)]
    for login_s, e in hits:
        attempts.insert(R.randint(100, len(attempts) - 100), (login_s, "ok", e))
    t = s0
    for login_s, res, e in attempts:
        ip = R.choice(bot_ips)
        ua = R.choice(UAS)
        if res == "ok":
            if e is dB:
                s = sid()
                auth.append((t, {"event": "password_check", "login": login_s, "ip": ip, "device": None, "ua": ua,
                                 "result": "ok"}))
                auth.append((t + 0.3, {"event": "session_issued", "user": e["user"], "ip": ip, "device": None,
                                       "session": s}))
            else:
                auth.append((t, {"event": "password_check", "login": login_s, "ip": ip, "device": None, "ua": ua,
                                 "result": "ok"}))
                push(t + R.uniform(2, 6), e, "Timeout")
        else:
            auth.append((t, {"event": "password_check", "login": login_s, "ip": ip, "device": None, "ua": ua,
                             "result": res}))
        t += R.expovariate(1 / 3.4)

    # follow-ups
    auth.append((datetime(2026, 11, 6, 8, 47, tzinfo=UTC).timestamp(), {"event": "password_reset", "user": dA["user"],
                                                                         "by": "self"}))
    auth.append((datetime(2026, 11, 6, 13, 5, tzinfo=UTC).timestamp(), {"event": "password_reset", "user": dB["user"],
                                                                         "by": "helpdesk"}))

    # D4: new laptop over the VPN two days later, legit exports
    t = datetime(2026, 11, 8, 9, 12, tzinfo=UTC).timestamp()
    nd = did()
    vip = vpn_ip()
    s, t = login(dD4, t, vip, nd, UAS[1], pushes=("Approved",))
    browse(dD4, s, t + 5, t + 6 * 3600, lambda: vip, UAS[1], export_rate=0.3)
    dD4["devices"].append(nd)

    # D3: travelling with a new phone-tethered laptop, push fatigue-like pattern, not from stuffing
    t = datetime(2026, 11, 10, 16, 40, tzinfo=UTC).timestamp()
    tip = rand_ip()
    nd3 = did()
    s, t = login(dD3, t, tip, nd3, UAS[3], pushes=("Timeout", "Timeout", "Denied", "Timeout", "Approved"))
    browse(dD3, s, t + 5, t + 4 * 3600, lambda: tip, UAS[3], export_rate=0.35)

    # D5: cleared cookies at home, new device id, normal day
    t = datetime(2026, 11, 9, 7, 55, tzinfo=UTC).timestamp()
    nd5 = did()
    s, t = login(dD5, t, dD5["home"], nd5, dD5["ua"], pushes=("Approved",))
    browse(dD5, s, t + 5, t + 7 * 3600, lambda: dD5["home"], dD5["ua"], export_rate=0.25)

    # the attacker: residential proxies, own device, push fatigue, bulk exports
    atk_dev = did()
    proxies = [rand_ip() for _ in range(9)]
    atk_total = 0
    atk_sessions = []
    for start, pushes, npages in ((datetime(2026, 11, 8, 19, 31, tzinfo=UTC), ("Denied", "Denied", "Timeout", "Timeout",
                                                                              "Denied", "Approved"), 17),
                                  (datetime(2026, 11, 9, 20, 4, tzinfo=UTC), ("Denied", "Timeout", "Approved"), 12)):
        ip0 = R.choice(proxies)
        s, t = login(real, start.timestamp(), ip0, atk_dev, UAS[0], typed=real["email"], pushes=pushes)
        atk_sessions.append(s)
        exports = []
        ds = "customers" if not atk_sessions[:-1] else "contracts"
        for p in range(1, npages + 1):
            if R.random() < 0.15:
                exports.append((f"/api/v2/reports/export?dataset={ds}&page={p}&size=5000", 429, 0))
            status = 200
            rec = 5000 if p < npages else R.randint(300, 4999)
            exports.append((f"/api/v2/reports/export?dataset={ds}&page={p}&size=5000", status, rec))
            atk_total += rec
        exports.insert(0, ("/app/reports", 200, None))
        browse(real, s, t + 8, t + 10 * 3600, lambda: R.choice(proxies), UAS[0], exports=exports)
    # the employee kept working normally from home on the same days (already simulated above), plus extra exports
    for day in (8, 9):
        t = datetime(2026, 11, day, 18, 50, tzinfo=UTC).timestamp()
        dev = real["devices"][0]
        s, t = login(real, t, real["home"], dev, real["ua"], pushes=("Approved",))
        browse(real, s, t + 5, t + 3 * 3600, lambda: real["home"], real["ua"], export_rate=0.4)

    # every device of a stuffing-hit account that appears in a session before 6 Nov is its own
    first_seen = {}
    for ts, rec in sorted(auth, key=lambda x: x[0]):
        if rec["event"] == "session_issued" and rec["device"]:
            first_seen.setdefault((rec["user"], rec["device"]), ts)
    cutoff = datetime(2026, 11, 6, tzinfo=UTC).timestamp()
    for e in (real, dA, dB, dD4):
        for dv in e["devices"]:
            if dv != nd:
                assert first_seen.get((e["user"], dv), 1e18) < cutoff, (e["user"], dv)

    # ---- write files ----
    with open(os.path.join(OUT, "directory", "employees.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["username", "email", "display_name", "department", "mfa_method"])
        for e in sorted(emps, key=lambda e: e["user"]):
            w.writerow([e["user"], e["email"], e["name"], e["dept"], e["mfa"]])
    with open(os.path.join(OUT, "network", "vpn_egress.txt"), "w") as f:
        f.write("# Public egress ranges of the corporate VPN concentrators\n")
        for n in VPN:
            f.write(f"{n}\n")

    auth.sort(key=lambda x: x[0])
    files = {}
    for ts, rec in auth:
        day = datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d")
        files.setdefault(day, []).append(json.dumps({"ts": int(ts * 1000), **rec}))
    for day, lines in files.items():
        with open(os.path.join(OUT, "auth", f"auth-{day}.jsonl"), "w") as f:
            f.write("\n".join(lines) + "\n")

    mfa.sort()
    with open(os.path.join(OUT, "mfa", "push_log.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Timestamp (Pacific)", "User", "Factor", "Result"])
        for ts, email, res in mfa:
            w.writerow([datetime.fromtimestamp(ts, LA).strftime("%m/%d/%Y %I:%M:%S %p"), email, "Push", res])

    web.sort(key=lambda x: x[0])
    with open(os.path.join(OUT, "web", "access.log"), "w") as f:
        for ts, p in web:
            stamp = datetime.fromtimestamp(ts, WEB_TZ).strftime("%d/%b/%Y:%H:%M:%S %z")
            size = R.randint(800, 9000) if p["rec"] is None else 120 + p["rec"] * 41 + R.randint(0, 40)
            rec = "-" if p["rec"] is None else str(p["rec"])
            f.write(f'{p["ip"]} - {p["user"]} [{stamp}] "GET {p["path"]} HTTP/1.1" {p["status"]} {size} "-" '
                    f'"{p["ua"]}" sid={p["sid"]} rec={rec}\n')

    # naive variants for the rationale
    def exported(user, sessions=None):
        return sum(p["rec"] for _, p in web if p["user"] == user and p["rec"] and p["status"] == 200
                   and (sessions is None or p["sid"] in sessions))

    print(f"# real={real['user']} decoys: mfa-timeout+reset={dA['user']} nomfa-session={dB['user']} "
          f"vpn-newlaptop={dD4['user']} fatigue-no-stuffing={dD3['user']} new-cookie={dD5['user']}")
    print(f"# naive: all of {real['user']}'s exports = {exported(real['user'])}; "
          f"incl. 429 rows' rec (0) = same; attacker sessions = {atk_sessions}")
    print(json.dumps({"account": real["user"], "records": exported(real["user"], set(atk_sessions))},
                     separators=(",", ":")))
    assert exported(real["user"], set(atk_sessions)) == atk_total


if __name__ == "__main__":
    main()
