"""Generate data/ for df-freezer-excursions and print the ground-truth answer."""
import os
import shutil
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
rng = np.random.default_rng(20260801)

UNITS = [f"F{i:02d}" for i in range(1, 25)]
START = datetime(2026, 8, 1, tzinfo=timezone.utc)
NDAYS = 30
SPD = 96
NSLOT = NDAYS * SPD
THRESH = -15.0


def true_series():
    """Temperature in deg C, 0.1 resolution, never within 0.2 of the threshold."""
    base = np.empty(NSLOT)
    x = 0.0
    for i in range(NSLOT):
        x = 0.85 * x + rng.normal(0, 0.35)
        base[i] = -19.6 + x
    base = np.minimum(base, -16.2)
    temps = base.copy()
    events = []
    n_ev = rng.poisson(9)
    for _ in range(n_ev):
        start = int(rng.integers(0, NSLOT - 10))
        length = int(rng.choice([1, 1, 2, 2, 3, 3, 4, 5, 6, 8]))
        events.append((start, length, "hot"))
    for _ in range(rng.poisson(5)):  # near misses that stay below threshold
        start = int(rng.integers(0, NSLOT - 10))
        events.append((start, int(rng.integers(2, 6)), "near"))
    for start, length, kind in events:
        for k in range(length):
            if kind == "hot":
                v = rng.uniform(-14.7, -9.0)
            else:
                v = rng.uniform(-15.9, -15.3)
            temps[start + k] = max(temps[start + k], v) if kind == "hot" else max(temps[start + k], v)
    return np.round(temps, 1), events


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "readings"))

    truth = {}
    for u in UNITS:
        temps, events = true_series()
        # force some excursions across midnight
        for _ in range(int(rng.integers(0, 3))):
            d = int(rng.integers(1, NDAYS))
            s = d * SPD - int(rng.integers(1, 3))
            for k in range(int(rng.integers(3, 6))):
                temps[s + k] = round(float(rng.uniform(-14.5, -10.0)), 1)
        # observation layer: None = no row, "blank", "reset", or float
        obs = [float(t) for t in temps]
        status = ["ok"] * NSLOT
        for i in range(NSLOT):
            r = rng.random()
            if r < 0.006:
                status[i] = "missing"
            elif r < 0.010:
                status[i] = "blank"
            elif r < 0.012:
                status[i] = "reset"
        # inject breaks inside hot runs
        hot = [i for i in range(1, NSLOT - 1) if temps[i] > THRESH and temps[i - 1] > THRESH and temps[i + 1] > THRESH]
        for i in rng.choice(hot, size=min(len(hot), 2), replace=False) if hot else []:
            status[int(i)] = str(rng.choice(["missing", "blank", "reset"]))
        truth[u] = (obs, status)

    # firmware upgrade: Fahrenheit + epoch ms from a given day on
    fw_units = sorted(rng.choice(UNITS, size=9, replace=False).tolist())
    fw_day = {u: int(rng.integers(7, 23)) for u in fw_units}

    for u in UNITS:
        obs, status = truth[u]
        udir = os.path.join(OUT, "readings", u)
        os.makedirs(udir)
        for d in range(NDAYS):
            day = START + timedelta(days=d)
            v2 = u in fw_day and d >= fw_day[u]
            rows = []
            for s in range(d * SPD, (d + 1) * SPD):
                st = status[s]
                if st == "missing":
                    continue
                ts = START + timedelta(minutes=15 * s)
                if v2:
                    jitter = int(rng.integers(-45000, 45000))
                    tcol = str(int(ts.timestamp() * 1000) + jitter)
                    if st == "blank":
                        val = ""
                    elif st == "reset":
                        val = "185.0"
                    else:
                        val = f"{obs[s] * 9 / 5 + 32:.1f}"
                else:
                    tcol = ts.strftime("%Y-%m-%d %H:%M:%S")
                    if st == "blank":
                        val = ""
                    elif st == "reset":
                        val = "85.0"
                    else:
                        val = f"{obs[s]:.1f}"
                rows.append(f"{tcol},{val}")
            header = "epoch_ms,temp_f" if v2 else "timestamp,temp_c"
            # re-uploaded duplicate rows
            if rng.random() < 0.12 and len(rows) > 10:
                k = int(rng.integers(2, 8))
                at = int(rng.integers(0, len(rows) - k))
                dup = rows[at:at + k]
                pos = int(rng.integers(at + k, len(rows) + 1))
                rows = rows[:pos] + dup + rows[pos:]
            name = day.strftime("%Y-%m-%d")
            if rng.random() < 0.06 and len(rows) > 20:
                cut = int(rng.integers(20, len(rows) - 5))
                overlap = int(rng.integers(1, 5))
                parts = [rows[:cut], rows[cut - overlap:]]
                for pi, part in enumerate(parts):
                    fn = f"{name}.csv" if pi == 0 else f"{name}_2.csv"
                    with open(os.path.join(udir, fn), "w") as f:
                        f.write(header + "\n" + "\n".join(part) + "\n")
            else:
                with open(os.path.join(udir, f"{name}.csv"), "w") as f:
                    f.write(header + "\n" + "\n".join(rows) + "\n")

    # ground truth
    def count(obs_status, mode="truth"):
        total = 0
        for u in UNITS:
            obs, status = obs_status[u]
            run = 0
            for s in range(NSLOT):
                good = status[s] == "ok" and obs[s] > THRESH
                if mode == "per_day" and s % SPD == 0:
                    if run >= 2:
                        total += 1
                    run = 0
                if good:
                    run += 1
                else:
                    if run >= 2:
                        total += 1
                    run = 0
            if run >= 2:
                total += 1
        return total

    ans = count(truth)
    naive_day = count(truth, "per_day")
    # naive: readings in v2 files taken as Celsius (always above threshold) and resets as readings
    naive_truth = {}
    for u in UNITS:
        obs, status = truth[u]
        o2, s2 = list(obs), list(status)
        for s in range(NSLOT):
            v2 = u in fw_day and s // SPD >= fw_day[u]
            if s2[s] == "reset":
                s2[s] = "ok"
                o2[s] = 85.0
            elif v2 and s2[s] == "ok":
                o2[s] = obs[s] * 9 / 5 + 32
        naive_truth[u] = (o2, s2)
    print(f"# firmware v2 units: {fw_day}")
    print(f"# naive (split at midnight): {naive_day}; naive (no unit/reset handling): {count(naive_truth)}")
    print(ans)


if __name__ == "__main__":
    main()
