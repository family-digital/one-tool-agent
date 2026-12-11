"""Generator for ss-ticket-backlog. Writes data/ and prints the ground truth."""
import csv, os, random, shutil
from datetime import datetime, timedelta, timezone

rng = random.Random(3141)
CUTOFF = datetime(2026, 3, 31, 23, 59, 59, tzinfo=timezone.utc)
shutil.rmtree("data", ignore_errors=True)
os.makedirs("data/tickets")

# ---------- accounts ----------
names = ["Acme", "Birch", "Cobalt", "Delta", "Ember", "Fable", "Granite", "Harbor", "Iris", "Juno", "Kepler",
         "Lumen", "Maple", "Nimbus", "Orchid", "Pioneer", "Quartz", "Raven", "Summit", "Tidal", "Umbra",
         "Vertex", "Willow", "Xenon", "Yonder", "Zephyr"]
suffix = ["Labs", "Health", "Foods", "Logistics", "Media", "Bank", "Retail", "Energy", "Studios", "Systems"]
accts = sorted(rng.sample(range(1000, 9999), 130))
accts = [f"ACC-{a}" for a in accts]
acct_name = {a: f"{rng.choice(names)} {rng.choice(suffix)}" for a in accts}
merge = {}   # a -> (b, date)
pool = accts[:]
rng.shuffle(pool)
# chains: a1 -> a2 -> a3, some merges after the cutoff
for i in range(0, 24, 3):
    a, b, c = pool[i], pool[i + 1], pool[i + 2]
    merge[a] = (b, datetime(2026, rng.randint(1, 3), rng.randint(1, 28), tzinfo=timezone.utc))
    merge[b] = (c, datetime(2026, rng.randint(1, 3), rng.randint(1, 28), tzinfo=timezone.utc))
for i in range(24, 36, 2):
    a, b = pool[i], pool[i + 1]
    merge[a] = (b, datetime(2026, 4, rng.randint(1, 20), tzinfo=timezone.utc) if i % 4 == 0 else datetime(2026, 2, rng.randint(1, 28), tzinfo=timezone.utc))
with open("data/accounts.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["account_id", "name", "tier", "merged_into", "merged_on"])
    for a in accts:
        b, d = merge.get(a, ("", None))
        w.writerow([a, acct_name[a], rng.choice(["standard", "business", "enterprise"]), b, d.strftime("%Y-%m-%d") if d else ""])

def surviving(a, honour_dates=True):
    while a in merge and (not honour_dates or merge[a][1] <= CUTOFF):
        a = merge[a][0]
    return a

# ---------- tickets ----------
weights = [1.0 / (i + 1) ** 0.9 for i in range(len(accts))]
acct_order = accts[:]
rng.shuffle(acct_order)
SUBJ = ["Export to CSV fails", "Login loop on SSO", "Invoice shows wrong VAT", "Webhook retries flood endpoint",
        "Dashboard times out", "API returns 502", "Password reset email missing", "Duplicate charges",
        "Report totals off by one day", "Mobile app crashes on launch", "Cannot add new user", "Slow search",
        "Data import stuck at 99%", "Audit log gaps", "Timezone wrong in schedules"]
AGENTS = ["j.ortiz", "m.chen", "k.ali", "s.novak", "p.reyes", "a.berg", "customer", "system"]
OFFS = [-8, -5, -4, 0, 0, 0, 1, 2, 5.5, 9]

def fmt(t):
    tz = timezone(timedelta(hours=rng.choice(OFFS)))
    return t.astimezone(tz).isoformat(timespec="seconds")

tickets = []
ids = rng.sample(range(10000, 99999), 820)
start = datetime(2025, 11, 1, tzinfo=timezone.utc)
for k, tid in enumerate(ids):
    tid = f"TCK-{tid}"
    acct = rng.choices(acct_order, weights)[0]
    created = start + timedelta(minutes=rng.randint(0, 152 * 24 * 60 + 2 * 24 * 60))  # to ~Apr 2
    if rng.random() < 0.05:
        created = CUTOFF - timedelta(minutes=rng.randint(1, 600))
    pr = rng.choices(["P1", "P2", "P3", "P4"], [0.1, 0.25, 0.4, 0.25])[0]
    ev = [(created, "system", "ticket opened")]
    status, prio, cur_acct = "open", pr, acct
    t = created
    for _ in range(rng.choice([0, 1, 2, 3, 4, 5, 6])):
        t = t + timedelta(minutes=rng.randint(20, 60 * 24 * 12))
        r = rng.random()
        if r < 0.45:
            nxt = rng.choice({"open": ["pending", "resolved", "closed"], "pending": ["open", "resolved"],
                              "resolved": ["reopened", "closed"], "closed": ["reopened"],
                              "reopened": ["resolved", "pending", "closed"]}[status])
            ev.append((t, rng.choice(AGENTS[:6]) if nxt != "reopened" else "customer", f"status changed {status} -> {nxt}"))
            status = nxt
        elif r < 0.7:
            np_ = rng.choice([p for p in ["P1", "P2", "P3", "P4"] if p != prio])
            ev.append((t, rng.choice(AGENTS[:6]), f"priority changed {prio} -> {np_}"))
            prio = np_
        elif r < 0.8 and tickets:
            other = rng.choice(tickets)["id"]
            ev.append((t, rng.choice(AGENTS[:6]), f"marked as duplicate of {other}"))
            status = "closed"
        elif r < 0.88:
            na = rng.choice(acct_order[:40])
            if na != cur_acct:
                ev.append((t, rng.choice(AGENTS[:6]), f"account changed {cur_acct} -> {na}"))
                cur_acct = na
        else:
            ev.append((t, rng.choice(AGENTS), "comment added"))
    # events right around the cutoff in other time zones
    if rng.random() < 0.08:
        tt = CUTOFF + timedelta(minutes=rng.randint(-240, 240))
        if tt > ev[-1][0]:
            nxt = "resolved" if status in ("open", "pending", "reopened") else "reopened"
            ev.append((tt, "m.chen", f"status changed {status} -> {nxt}"))
            status = nxt
    tags = rng.sample(["billing", "export", "sso", "api", "mobile", "performance", "data", "ui"], rng.randint(1, 3))
    if rng.random() < 0.06:
        tags.append("test")
    tickets.append({"id": tid, "acct": acct, "created": created, "prio0": pr, "events": ev, "tags": tags,
                    "subject": rng.choice(SUBJ)})

DESC_NOISE = [
    "Customer says the issue started after the last release.",
    "Previous agent wrote: \"status changed open -> resolved\" by mistake in the notes, please ignore.",
    "Escalation requested by the account manager; treat as P1 if it happens again.",
    "Workaround: clear the cache and retry.",
    "Related to the outage on the 14th.",
    "Customer copied the old log line: priority changed P4 -> P1 (from their own tracker).",
]
for tk in tickets:
    fe = list(tk["events"])
    if rng.random() < 0.35:
        rng.shuffle(fe)
    tk["file_events"] = fe

# ---------- ground truth ----------
OPEN = {"open", "pending", "reopened"}
def evaluate(honour_cutoff=True, honour_merge_dates=True, skip_test=True, sort_events=True, min_count=4):
    count = {}
    for tk in tickets:
        if skip_test and "test" in tk["tags"]:
            continue
        evs = sorted(tk["events"], key=lambda e: e[0]) if sort_events else tk["file_events"]
        if honour_cutoff and tk["created"] > CUTOFF:
            continue
        status, prio, acct = "open", tk["prio0"], tk["acct"]
        for t, who, what in evs:
            if honour_cutoff and t > CUTOFF:
                continue
            if what.startswith("status changed"):
                status = what.split("-> ")[1]
            elif what.startswith("priority changed"):
                prio = what.split("-> ")[1]
            elif what.startswith("marked as duplicate"):
                status = "closed"
            elif what.startswith("account changed"):
                acct = what.split("-> ")[1]
        if status in OPEN and prio in ("P1", "P2"):
            a = surviving(acct, honour_merge_dates)
            count[a] = count.get(a, 0) + 1
    return sorted(a for a, c in count.items() if c >= min_count), count


# test tickets that would push accounts sitting at 3 over the threshold
_, pre_cnt = evaluate()
at3 = sorted(a for a, c in pre_cnt.items() if c == 3)
for a in rng.sample(at3, 3):
    created = CUTOFF - timedelta(days=rng.randint(3, 40))
    tid = f"TCK-{rng.choice([x for x in range(10000, 99999) if f'TCK-{x}' not in {t['id'] for t in tickets}])}"
    tk = {"id": tid, "acct": a, "created": created, "prio0": "P2", "subject": rng.choice(SUBJ),
          "events": [(created, "system", "ticket opened")], "tags": ["test", rng.choice(["api", "ui"])]}
    tk["file_events"] = list(tk["events"])
    tickets.append(tk)

for tk in tickets:
    fe = tk["file_events"]
    lines = [f"{fmt(t)} | {who} | {what}" for t, who, what in fe]
    body = [f"Ticket: {tk['id']}", f"Account: {tk['acct']}", f"Subject: {tk['subject']}", f"Priority: {tk['prio0']}",
            f"Created: {fmt(tk['created'])}", f"Tags: {', '.join(tk['tags'])}", "", "--- activity ---"] + lines + \
           ["--- description ---"] + rng.sample(DESC_NOISE, rng.randint(1, 3))
    with open(f"data/tickets/{tk['id']}.txt", "w") as f:
        f.write("\n".join(body) + "\n")


ans, cnt = evaluate()
print("counts>=2:", sorted((c, a) for a, c in cnt.items() if c >= 2))
print("variant: no cutoff", evaluate(honour_cutoff=False)[0] == ans)
print("variant: merges regardless of date", evaluate(honour_merge_dates=False)[0] == ans)
print("variant: test tickets kept", evaluate(skip_test=False)[0] == ans)
print("variant: file order", evaluate(sort_events=False)[0] == ans)
print("ANSWER", ",".join(ans))
